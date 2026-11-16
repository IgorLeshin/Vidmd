import ctypes
import html
import os

from PyQt5.QtCore import Qt, QTimer, QThread, QPoint, QEvent, pyqtSignal
from PyQt5.QtGui import QKeySequence, QCursor, QImage
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QAction, QFileDialog, QLabel, QStatusBar, QToolTip, QShortcut, QDialog, QPushButton, QStyle,
)

from player.video_widget import VideoWidget
from player.control_bar import ControlBar
from player.frame_saver import FrameSaver
from player.settings import AppSettings, SettingsDialog
from player.theme import apply as apply_theme
from player.thumbnail_worker import ThumbnailWorker
from player.preview_popup import PreviewPopup
from player.about_dialog import AboutDialog
from player.i18n import tr
from player.media_scan import KNOWN_VIDEO_EXTS, probe_video_content
from player import playlist_io
from player.playlist_controller import PlaylistController
from player import debug_log
from player.minimize_pause import MinimizePause
from player import vmde_ui
from player import vmde
from player import media_info


def _video_filter() -> str:
    return (
        f'{tr("Video Files")} (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm '
        f'*.ts *.m2ts *.m4v *.3gp *.ogv *.mpg *.mpeg *.vmde);;{tr("All Files")} (*)'
    )


class _MediaInfoLabel(QLabel):
    """Status-bar label whose tooltip is built at the moment it is shown, so
    it only appears over the video info and always reflects current values."""

    def __init__(self, tooltip_provider, parent=None):
        super().__init__(parent)
        self._tooltip_provider = tooltip_provider

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            html = self._tooltip_provider() if self.text() else ''
            if html:
                QToolTip.showText(e.globalPos(), html, self)
            else:
                QToolTip.hideText()
                e.ignore()
            return True
        return super().event(e)


class MainWindow(QMainWindow):
    _thumb_notify = pyqtSignal(str, int, int)    # path, thumb_w, thumb_h → worker.set_file
    _thumb_shutdown = pyqtSignal()               # → worker.shutdown

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Vidmd')
        self.resize(960, 600)
        self.setAcceptDrops(True)

        self._settings = AppSettings()
        apply_theme(QApplication.instance(), self._settings.theme())

        # Central widget — use ID selector so the black background doesn't
        # propagate to child widgets (control bar, etc.)
        central = QWidget()
        central.setObjectName('central')
        central.setStyleSheet('#central { background: black; }')
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Video surface
        self.video_widget = VideoWidget()
        layout.addWidget(self.video_widget, 1)

        # Control bar
        self._control_bar = ControlBar(
            initial_volume=self._settings.volume(),
            initial_speeds=self._settings.speeds(),
            initial_frame_intervals=self._settings.frame_intervals(),
        )
        layout.addWidget(self._control_bar)

        # Frame saver (captures via the mpv handle the widget owns)
        self._frame_saver = FrameSaver(self.video_widget, parent=self)

        # Thumbnail preview worker (background thread, separate mpv instance)
        self._thumb_thread = QThread(self)
        self._thumb_worker = ThumbnailWorker()
        self._thumb_worker.moveToThread(self._thumb_thread)
        self._thumb_thread.started.connect(self._thumb_worker._init_timer)
        self._thumb_popup = PreviewPopup()
        self._thumb_hover_active = False
        self._thumb_thread.start()

        # Status bar
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._filename_label = QLabel(tr('No file loaded'))
        self._media_label = _MediaInfoLabel(self._media_tooltip_html)
        self._status_bar.addWidget(self._filename_label, 1)
        self._status_bar.addPermanentWidget(self._media_label)

        # Frame walk timer
        self._fw_timer = QTimer(self)
        self._fw_timer.timeout.connect(self._fw_step)
        self._fw_direction = 1   # 1 = forward, -1 = backward
        self._fw_just_wrapped = False

        # Pause on minimize / resume on restore
        self._minimize_pause = MinimizePause()

        # Loop + AB markers state
        self._loop_on = False
        self._marker_a_ms: int | None = None
        self._marker_b_ms: int | None = None

        # Playlist (dockable panel + background folder scanner)
        self._playlist = PlaylistController(self._settings, parent=self)
        self._playlist_dock = self._playlist.dock
        self.addDockWidget(Qt.RightDockWidgetArea, self._playlist_dock)
        # Non-animated separator moves apply immediately — the animation can land
        # on a stale geometry when the central widget is a QOpenGLWidget.
        self.setDockOptions(self.dockOptions() & ~QMainWindow.AnimatedDocks)
        self._playlist_dock.topLevelChanged.connect(self._nudge_dock_layout)
        self._playing_from_playlist = False
        self._current_motion_ms: 'int | None' = None
        self._dock_visible_before_fs = False
        self._motion_mode = False
        self._dock_visible_before_motion_mode: 'bool | None' = None

        self._build_menus()
        self._bind_signals()
        self._bind_shortcuts()
        self._restore_playlist_ui_state()

        # Apply saved volume after everything is wired
        self.video_widget.set_volume(self._settings.volume())

    # ------------------------------------------------------------------ #
    # Menus
    # ------------------------------------------------------------------ #

    def _build_menus(self):
        mb = self.menuBar()

        file_menu = mb.addMenu(tr('&File'))
        open_act = QAction(tr('&Open...'), self)
        open_act.setShortcut('Ctrl+O')
        open_act.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_act)
        file_menu.addSeparator()
        open_pl_act = QAction(tr('Open Playlist...'), self)
        open_pl_act.triggered.connect(self._open_playlist_dialog)
        file_menu.addAction(open_pl_act)
        save_pl_act = QAction(tr('Save Playlist...'), self)
        save_pl_act.triggered.connect(self._save_playlist_dialog)
        file_menu.addAction(save_pl_act)
        file_menu.addSeparator()
        exit_act = QAction(tr('E&xit'), self)
        exit_act.setShortcut('Alt+F4')
        exit_act.triggered.connect(self.close)
        file_menu.addAction(exit_act)

        tools_menu = mb.addMenu(tr('&Tools'))
        settings_act = QAction(tr('&Settings...'), self)
        settings_act.triggered.connect(self._open_settings)
        tools_menu.addAction(settings_act)
        tools_menu.addSeparator()
        protect_act = QAction(tr('Protect files (encrypt)…'), self)
        protect_act.triggered.connect(lambda: self._run_playlist_crypto(True))
        tools_menu.addAction(protect_act)
        unprotect_act = QAction(tr('Unprotect files (decrypt)…'), self)
        unprotect_act.triggered.connect(lambda: self._run_playlist_crypto(False))
        tools_menu.addAction(unprotect_act)

        view_menu = mb.addMenu(tr('&View'))
        self._playlist_act = QAction(tr('&Playlist'), self)
        self._playlist_act.setCheckable(True)
        self._playlist_act.setShortcut('Ctrl+L')
        self._playlist_act.triggered.connect(self._playlist_dock.setVisible)
        view_menu.addAction(self._playlist_act)
        self._motion_mode_act = QAction(tr('Motion detector mode'), self)
        self._motion_mode_act.setCheckable(True)
        self._motion_mode_act.toggled.connect(self._set_motion_mode)
        view_menu.addAction(self._motion_mode_act)

        help_menu = mb.addMenu(tr('&Help'))
        about_act = QAction(tr('&About Vidmd...'), self)
        about_act.triggered.connect(self._open_about)
        help_menu.addAction(about_act)

        # Corner widget: Save Frame, Log, Always-on-top
        corner = QWidget()
        corner_layout = QHBoxLayout(corner)
        corner_layout.setContentsMargins(0, 1, 4, 1)
        corner_layout.setSpacing(2)

        self._save_btn = QPushButton(tr('Frame'))
        self._save_btn.setToolTip(tr('Save current frame (Ctrl+S)'))
        self._save_btn.setFixedWidth(52)

        self._log_btn = QPushButton()
        self._log_btn.setToolTip(tr('Enable debug log'))
        self._log_btn.setFixedWidth(32)
        self._log_btn.setCheckable(True)
        self._log_btn.setIcon(QApplication.style().standardIcon(QStyle.SP_FileDialogDetailedView))

        self._pl_btn = QPushButton('▤')
        self._pl_btn.setToolTip(tr('Playlist (Ctrl+L)'))
        self._pl_btn.setFixedWidth(28)
        self._pl_btn.setCheckable(True)
        self._pl_btn.clicked.connect(self._playlist_dock.setVisible)

        self._motion_mode_btn = QPushButton('🎥')
        self._motion_mode_btn.setToolTip(tr('Motion detector mode'))
        self._motion_mode_btn.setFixedWidth(28)
        self._motion_mode_btn.setCheckable(True)
        self._motion_mode_btn.toggled.connect(self._set_motion_mode)

        # Keep zoom / pan when the next file loads. Session-only: always
        # starts unchecked (not persisted, unlike the 📌 pin).
        self._keep_zoom_btn = QPushButton('⊕')
        self._keep_zoom_btn.setToolTip(tr('Keep zoom when opening the next file'))
        self._keep_zoom_btn.setFixedWidth(28)
        self._keep_zoom_btn.setCheckable(True)
        self._keep_zoom_btn.toggled.connect(self.video_widget.set_keep_zoom)

        self._fs_btn = QPushButton('⛶')
        self._fs_btn.setToolTip(tr('Full Screen (F11)'))
        self._fs_btn.setFixedWidth(28)
        self._fs_btn.clicked.connect(self.toggle_fullscreen)

        self._pin_btn = QPushButton('📌')
        self._pin_btn.setToolTip(tr('Always on top'))
        self._pin_btn.setFixedWidth(30)
        self._pin_btn.setCheckable(True)
        self._pin_btn.setChecked(self._settings.always_on_top())

        corner_layout.addWidget(self._save_btn)
        corner_layout.addWidget(self._log_btn)
        corner_layout.addSpacing(8)
        corner_layout.addWidget(self._pl_btn)
        corner_layout.addWidget(self._motion_mode_btn)
        corner_layout.addSpacing(8)
        corner_layout.addWidget(self._keep_zoom_btn)
        corner_layout.addSpacing(8)
        corner_layout.addWidget(self._fs_btn)
        corner_layout.addWidget(self._pin_btn)
        mb.setCornerWidget(corner, Qt.TopRightCorner)

    # ------------------------------------------------------------------ #
    # Signal wiring
    # ------------------------------------------------------------------ #

    def _bind_signals(self):
        vw = self.video_widget
        cb = self._control_bar

        # mpv events → UI
        vw._bridge.playing.connect(self._on_playing)
        vw._bridge.paused.connect(self._on_paused)
        vw._bridge.stopped.connect(self._on_stopped)
        vw._bridge.end_reached.connect(self._on_end_reached)
        vw._bridge.length_changed.connect(self._update_status_bar)
        vw._bridge.error.connect(self._on_error)
        vw.position_updated.connect(self._on_position_updated)
        vw.double_clicked.connect(self.toggle_fullscreen)

        # ControlBar → player
        cb.play_pause_clicked.connect(self._toggle_play_pause)
        cb.stop_clicked.connect(self._on_stop_requested)
        cb.seek_backward_clicked.connect(
            lambda: vw.seek_backward(self._settings.seek_step_ms()))
        cb.seek_forward_clicked.connect(
            lambda: vw.seek_forward(self._settings.seek_step_ms()))
        cb.prev_frame_clicked.connect(vw.prev_frame)
        cb.next_frame_clicked.connect(vw.next_frame)
        cb.seeked.connect(vw.seek_to_position)
        cb.seeked.connect(self._on_user_seek)
        cb.volume_changed.connect(self._on_volume_changed)
        cb.mute_toggled.connect(vw.toggle_mute)
        cb.speed_changed.connect(vw.set_rate)
        cb.frame_walk_fwd.connect(self._on_fw_fwd)
        cb.frame_walk_bwd.connect(self._on_fw_bwd)
        cb.frame_interval_changed.connect(self._on_fw_interval)
        cb.loop_toggled.connect(self._on_loop_toggled)
        cb.marker_a_clicked.connect(self._on_marker_a_clicked)
        cb.marker_b_clicked.connect(self._on_marker_b_clicked)
        cb.jump_to_motion_clicked.connect(self._on_jump_to_motion_clicked)

        # Corner widget buttons
        self._save_btn.clicked.connect(lambda: self._frame_saver.save_frame(self))
        self._log_btn.clicked.connect(self._on_log_toggled)
        self._pin_btn.clicked.connect(self._on_always_on_top_toggled)

        # Playlist
        self._playlist.play_path.connect(self._play_from_playlist)
        self._playlist.current_motion_updated.connect(self._on_current_motion_updated)
        self._playlist.scanning_changed.connect(self._on_motion_scanning_changed)
        self._playlist_dock.visibilityChanged.connect(self._playlist_act.setChecked)
        self._playlist_dock.visibilityChanged.connect(self._pl_btn.setChecked)

        # Thumbnail preview
        pb = self._control_bar._progress
        pb.hovered_ms.connect(self._on_progress_hover)
        pb.hovered_ms.connect(self._thumb_worker.request_thumbnail)
        pb.hover_left.connect(self._on_hover_left)
        self._thumb_worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        self._thumb_notify.connect(self._thumb_worker.set_file)
        self._thumb_shutdown.connect(self._thumb_worker.shutdown)

        # Frame saver feedback
        self._frame_saver.save_complete.connect(
            lambda p: self._status_bar.showMessage(
                tr('Saved: {}').format(os.path.basename(p)), 4000))
        self._frame_saver.save_failed.connect(
            lambda msg: self._status_bar.showMessage(tr('Error: {}').format(msg), 5000))

    # ------------------------------------------------------------------ #
    # Keyboard shortcuts (QShortcut — work even when video surface is focused)
    # ------------------------------------------------------------------ #

    def _bind_shortcuts(self):
        def sc(key, slot):
            QShortcut(QKeySequence(key), self).activated.connect(slot)

        sc('F11', self.toggle_fullscreen)
        sc('Escape', self._exit_fullscreen)
        sc('Space', self._toggle_play_pause)
        sc('Left', lambda: self.video_widget.seek_backward(
            self._settings.seek_step_ms()))
        sc('Right', lambda: self.video_widget.seek_forward(
            self._settings.seek_step_ms()))
        sc(',', self.video_widget.prev_frame)
        sc('.', self.video_widget.next_frame)
        sc('<', self.video_widget.prev_frame)
        sc('>', self.video_widget.next_frame)
        sc('Ctrl+0', self.video_widget.reset_zoom)
        sc('Ctrl+S', self._save_btn.click)
        sc('[', self._on_marker_a_clicked)
        sc(']', self._on_marker_b_clicked)

    # ------------------------------------------------------------------ #
    # Slots
    # ------------------------------------------------------------------ #

    def _on_playing(self):
        self.video_widget.start_polling()
        self._control_bar.set_playing_state(True)
        self._update_status_bar()

    def _on_paused(self):
        self._control_bar.set_playing_state(False)

    def _on_end_reached(self):
        """Video reached end of file."""
        if self._loop_on:
            # AB loop (both markers set): mpv handles it natively; EOF should never reach here.
            if self._marker_a_ms is not None and self._marker_b_ms is not None:
                return
            # Frame walk manages its own loop boundaries; don't call play() under it.
            if self._fw_timer.isActive():
                return
            # Simple loop: seek manually to the start (or marker A if set).
            in_pt = self._marker_a_ms if self._marker_a_ms is not None else 0
            self.video_widget.seek_to_position(in_pt)
            self.video_widget.play()
            return
        # Loop off — advance the playlist when we're playing from it.
        if self._playing_from_playlist and self._playlist.has_active_next():
            self._playlist.advance()
            return
        # Loop off — default behaviour.
        self.video_widget.stop_polling()
        self._control_bar.set_playing_state(False)
        self._stop_frame_walk()
        duration = self.video_widget.duration_ms()
        if duration > 0:
            self._control_bar.update_position(duration, duration)

    def _on_stopped(self):
        self.video_widget.stop_polling()
        self._control_bar.set_playing_state(False)
        self._stop_frame_walk()
        # Only tear down the UI when there is no current file (i.e. an explicit
        # Stop was requested via video_widget.stop() which clears current_path).
        # A Stopped event that arrives while a new file is loading must not
        # overwrite the already-set filename / progress.
        if not self.video_widget.current_path:
            self._reset_markers()
            self._control_bar.reset()
            self._filename_label.setText(tr('No file loaded'))
            self._media_label.setText('')

    def _on_stop_requested(self):
        self._stop_frame_walk()
        self._reset_markers()
        self.video_widget.stop()

    def _on_error(self):
        self._status_bar.showMessage(tr('Playback error'), 5000)

    def _on_position_updated(self, ms: int):
        duration = self.video_widget.duration_ms()
        self._control_bar.update_position(ms, duration)

    def _on_volume_changed(self, v: int):
        self.video_widget.set_volume(v)
        self._settings.set_volume(v)

    def _on_always_on_top_toggled(self, on: bool):
        self._settings.set_always_on_top(on)
        self._apply_always_on_top(on)

    def _apply_always_on_top(self, on: bool):
        fn = ctypes.windll.user32.SetWindowPos
        fn.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        fn(int(self.winId()), -1 if on else -2, 0, 0, 0, 0, 0x0003)

    def restore_window_flags(self):
        if self._settings.always_on_top():
            self._apply_always_on_top(True)

    def _on_log_toggled(self, on: bool):
        custom = self._settings.log_path() or None
        path = debug_log.logger.set_enabled(on, path=custom)
        if on and path:
            debug_log.log('logging enabled; file=%s' % self.video_widget.current_path)
            self._status_bar.showMessage(tr('Logging to: {}').format(path), 8000)
        else:
            self._status_bar.showMessage(tr('Logging stopped'), 4000)

    def _on_user_seek(self, _ms: int):
        self._stop_frame_walk()

    def _on_fw_fwd(self, checked: bool):
        if checked:
            self._fw_direction = 1
            self._fw_timer.start(int(self._control_bar.current_frame_interval_ms()))
        else:
            self._fw_timer.stop()

    def _on_fw_bwd(self, checked: bool):
        if checked:
            self._fw_direction = -1
            self._fw_timer.start(int(self._control_bar.current_frame_interval_ms()))
        else:
            self._fw_timer.stop()

    def _on_fw_interval(self, ms: float):
        if self._fw_timer.isActive():
            self._fw_timer.setInterval(int(ms))

    def _on_loop_toggled(self, on: bool):
        self._loop_on = on
        self._apply_loop_to_mpv()

    def _apply_loop_to_mpv(self):
        vw = self.video_widget
        if (self._loop_on
                and self._marker_a_ms is not None
                and self._marker_b_ms is not None):
            vw.set_ab_loop(min(self._marker_a_ms, self._marker_b_ms),
                           max(self._marker_a_ms, self._marker_b_ms))
        else:
            vw.clear_ab_loop()

    def _on_marker_a_clicked(self):
        if self._marker_a_ms is not None:
            self._marker_a_ms = None
        else:
            self._marker_a_ms = self.video_widget.position_ms()
        self._control_bar.set_marker_a_state(self._marker_a_ms is not None)
        self._control_bar.update_markers(self._marker_a_ms, self._marker_b_ms)
        self._apply_loop_to_mpv()

    def _on_marker_b_clicked(self):
        if self._marker_b_ms is not None:
            self._marker_b_ms = None
        else:
            self._marker_b_ms = self.video_widget.position_ms()
        self._control_bar.set_marker_b_state(self._marker_b_ms is not None)
        self._control_bar.update_markers(self._marker_a_ms, self._marker_b_ms)
        self._apply_loop_to_mpv()

    def _reset_markers(self):
        self._marker_a_ms = None
        self._marker_b_ms = None
        self._fw_just_wrapped = False
        self._control_bar.set_marker_a_state(False)
        self._control_bar.set_marker_b_state(False)
        self._control_bar.update_markers(None, None)
        self._apply_loop_to_mpv()

    _FW_BOUNDARY_MS = 50  # threshold to detect start/end boundary during frame walk

    def _fw_step(self):
        vw = self.video_widget

        # Skip boundary check on the tick immediately after a wrap seek
        if self._fw_just_wrapped:
            self._fw_just_wrapped = False
            if self._fw_direction > 0:
                vw.next_frame()
            else:
                vw.prev_frame()
            return

        if self._fw_direction > 0:
            if self._loop_on:
                pos = vw.position_ms()
                both = self._marker_a_ms is not None and self._marker_b_ms is not None
                out_pt = (max(self._marker_a_ms, self._marker_b_ms) if both
                          else vw.duration_ms())
                if out_pt > 0 and pos >= out_pt - self._FW_BOUNDARY_MS:
                    in_pt = min(self._marker_a_ms, self._marker_b_ms) if both else 0
                    vw.seek_to_position(in_pt)
                    self._fw_just_wrapped = True
                    return
            vw.next_frame()
        else:
            if self._loop_on:
                pos = vw.position_ms()
                both = self._marker_a_ms is not None and self._marker_b_ms is not None
                in_pt = (min(self._marker_a_ms, self._marker_b_ms) if both
                         else (self._marker_a_ms if self._marker_a_ms is not None else 0))
                if pos <= in_pt + self._FW_BOUNDARY_MS:
                    out_pt = (max(self._marker_a_ms, self._marker_b_ms) if both
                              else vw.duration_ms())
                    if out_pt > 0:
                        vw.seek_to_position(out_pt)
                        self._fw_just_wrapped = True
                    return
            vw.prev_frame()

    def _stop_frame_walk(self):
        self._fw_just_wrapped = False
        if self._fw_timer.isActive():
            self._fw_timer.stop()
            self._control_bar.reset_frame_walk()

    def _toggle_play_pause(self):
        if self.video_widget.is_playing():
            self.video_widget.pause()
        else:
            self._stop_frame_walk()
            self.video_widget.play()

    # Physical scan codes (Windows set-1) for keys whose CHARACTER depends on the
    # keyboard layout. Frame stepping and markers are bound to the physical key
    # so they work regardless of layout: on a Cyrillic (ЙЦУКЕН) layout , . [ ]
    # emit б ю х ъ, which a character-based QShortcut(',') never matches — that
    # was the bug where frame stepping / markers silently stopped working after a
    # layout switch. The QShortcuts in _bind_shortcuts still handle these on a
    # Latin layout, where they consume the event before keyPressEvent fires (so
    # there is no double trigger).
    _SCAN_PREV_FRAME = 0x33   # , <   (б Б on ЙЦУКЕН)
    _SCAN_NEXT_FRAME = 0x34   # . >   (ю Ю)
    _SCAN_MARKER_A = 0x1A     # [ {   (х Х)
    _SCAN_MARKER_B = 0x1B     # ] }   (ъ)

    def keyPressEvent(self, event):
        sc = event.nativeScanCode()
        if sc == self._SCAN_PREV_FRAME:
            self.video_widget.prev_frame()
        elif sc == self._SCAN_NEXT_FRAME:
            self.video_widget.next_frame()
        elif sc == self._SCAN_MARKER_A:
            self._on_marker_a_clicked()
        elif sc == self._SCAN_MARKER_B:
            self._on_marker_b_clicked()
        else:
            super().keyPressEvent(event)

    # ------------------------------------------------------------------ #
    # Thumbnail preview slots
    # ------------------------------------------------------------------ #

    def _notify_worker_file(self, path: str):
        w, h = self._settings.thumbnail_size()
        self._thumb_notify.emit(path, w, h)
        self._thumb_popup.set_size(w, h)

    def _on_progress_hover(self, _ms: int):
        if self.video_widget.current_path:
            self._thumb_hover_active = True

    def _on_hover_left(self):
        self._thumb_hover_active = False
        self._thumb_popup.hide_popup()

    def _on_thumbnail_ready(self, ms: int, image: QImage):
        if not self._thumb_hover_active:
            return
        self._thumb_popup.update_thumbnail(image, ms)
        pb = self._control_bar._progress
        bar_top = pb.mapToGlobal(QPoint(0, 0)).y()
        self._thumb_popup.show_at(QCursor.pos().x(), bar_top, self.frameGeometry())

    # ------------------------------------------------------------------ #
    # File open
    # ------------------------------------------------------------------ #

    def _load_path(self, path: str, demuxer_format: str = None, start_ms: int = None):
        """Shared load sequence for the file dialog, drop-replace, and playlist."""
        if not vmde_ui.ensure_unlocked(self, path):
            self._status_bar.showMessage(
                tr('Could not open: {}').format(os.path.basename(path)), 4000)
            return
        self._settings.set_last_directory(os.path.dirname(path))
        self._stop_frame_walk()
        self._reset_markers()
        self.video_widget.open_file(path, demuxer_format=demuxer_format, start_ms=start_ms)
        self._notify_worker_file(path)
        self._current_motion_ms = None
        self._control_bar.set_jump_to_motion_enabled(False)

    def _play_from_playlist(self, path: str, start_ms=None):
        self._playing_from_playlist = True
        self._load_path(path, start_ms=start_ms)
        self._current_motion_ms = start_ms
        self._control_bar.set_jump_to_motion_enabled(start_ms is not None)

    def _on_current_motion_updated(self, motion_ms) -> None:
        """A motion scan (re-)analyzed the file that's currently open."""
        self._current_motion_ms = motion_ms
        self._control_bar.set_jump_to_motion_enabled(motion_ms is not None)

    def _on_jump_to_motion_clicked(self) -> None:
        if self._current_motion_ms is not None:
            self.video_widget.seek_to_position(self._current_motion_ms)

    def open_file_dialog(self):
        start_dir = self._settings.last_directory()
        path, _ = QFileDialog.getOpenFileName(
            self, tr('Open Video File'), start_dir, _video_filter()
        )
        if path:
            self._playing_from_playlist = False
            self._playlist.clear_current_highlight()
            self._load_path(path)

    def _playlist_filter(self) -> str:
        return tr('Vidmd playlist (*.vidmd.json *.json)')

    def _save_playlist_dialog(self):
        start = self._settings.last_directory()
        path, _ = QFileDialog.getSaveFileName(
            self, tr('Save Playlist'),
            os.path.join(start, 'playlist.vidmd.json'), self._playlist_filter())
        if not path:
            return
        if not path.lower().endswith('.json'):
            path += '.vidmd.json'
        self._playlist.save_to_file(path)
        self._status_bar.showMessage(tr('Playlist saved'), 4000)

    def _open_playlist_dialog(self):
        start = self._settings.last_directory()
        path, _ = QFileDialog.getOpenFileName(
            self, tr('Open Playlist'), start, self._playlist_filter())
        if path:
            self._playlist_dock.show()
            self._playlist.load_from_file(path)

    # ------------------------------------------------------------------ #
    # Drag & Drop
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        if not paths:
            return
        event.acceptProposedAction()
        # Handle the drop only after the drag & drop operation has finished.
        # Inside dropEvent the source app (Explorer) is still in its modal drag
        # loop and owns the foreground, so a dialog opened here (e.g. the PIN
        # prompt for a protected file) would appear without keyboard focus
        # and Explorer would stay blocked until it closed.
        QTimer.singleShot(0, lambda: self._handle_drop(paths))

    def _handle_drop(self, paths):
        dirs = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if not os.path.isdir(p)]

        # A single playlist file is loaded into the queue, not played as video.
        if not dirs and len(files) == 1 and playlist_io.looks_like_playlist(files[0]):
            self._playlist_dock.show()
            self._playlist.load_from_file(files[0])
            return

        # A single plain file replaces the current video (legacy behaviour).
        if not dirs and len(files) == 1:
            self._drop_replace(files[0])
            return

        # Folder(s) or several files go to the playlist.
        self._playlist_dock.show()
        self._playlist.enqueue(paths, play_first=True)

    def _drop_replace(self, path: str):
        ext = os.path.splitext(path)[1].lower()
        demuxer_format = None
        if ext not in KNOWN_VIDEO_EXTS:
            if probe_video_content(path):
                pass  # magic bytes confirm video
            elif ext in ('.m', '.mp'):
                demuxer_format = 'mp4'  # treat as MP4 per requirement
            else:
                self._status_bar.showMessage(
                    tr('File not recognized as video: {}').format(
                        os.path.basename(path)), 4000)
                return
        self._playing_from_playlist = False
        self._playlist.clear_current_highlight()
        self._load_path(path, demuxer_format=demuxer_format)

    # ------------------------------------------------------------------ #
    # Fullscreen
    # ------------------------------------------------------------------ #

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            if not self._motion_mode:
                self._dock_visible_before_fs = self._playlist_dock.isVisible()
                self._playlist_dock.hide()
            self.showFullScreen()
            self.menuBar().hide()
            self.statusBar().hide()

    def _exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.menuBar().show()
            self.statusBar().show()
            if not self._motion_mode and self._dock_visible_before_fs:
                self._playlist_dock.show()

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #

    def _open_settings(self):
        dlg = SettingsDialog(self._settings, parent=self)
        if dlg.exec_() == QDialog.Accepted:
            self._control_bar.set_speeds(self._settings.speeds())
            self._control_bar.set_frame_intervals(self._settings.frame_intervals())
            if self.video_widget.current_path:
                self._notify_worker_file(self.video_widget.current_path)

    def _set_motion_mode(self, on: bool) -> None:
        if on == self._motion_mode:
            return
        self._motion_mode = on

        self._motion_mode_act.blockSignals(True)
        self._motion_mode_act.setChecked(on)
        self._motion_mode_act.blockSignals(False)
        self._motion_mode_btn.blockSignals(True)
        self._motion_mode_btn.setChecked(on)
        self._motion_mode_btn.blockSignals(False)

        if on:
            self._dock_visible_before_motion_mode = self._playlist_dock.isVisible()
            self._playlist_dock.show()
        elif self._dock_visible_before_motion_mode is not None:
            self._playlist_dock.setVisible(self._dock_visible_before_motion_mode)

        self._playlist_act.setEnabled(not on)
        self._pl_btn.setEnabled(not on)
        self._control_bar.set_jump_to_motion_visible(on)
        self._playlist.set_motion_mode(on)

    def _run_playlist_crypto(self, protect: bool) -> None:
        """Tools → Protect / Unprotect: works on the playlist (or its selection),
        so make sure the dock is visible — results appear there."""
        self._playlist_dock.show()
        if protect:
            self._playlist.protect_files()
        else:
            self._playlist.unprotect_files()

    def _on_motion_scanning_changed(self, scanning: bool) -> None:
        self._motion_mode_act.setEnabled(not scanning)
        self._motion_mode_btn.setEnabled(not scanning)

    def _open_about(self):
        AboutDialog(self).exec_()

    # ------------------------------------------------------------------ #
    # Playlist dock chrome persistence (not the queue contents)
    # ------------------------------------------------------------------ #

    def _nudge_dock_layout(self, *_):
        # Re-assert size constraints after a dock/undock so a stale separator
        # position can't persist (sticky with a QOpenGLWidget central widget).
        self._playlist_dock.widget().updateGeometry()
        self.centralWidget().updateGeometry()

    def _restore_playlist_ui_state(self):
        self._playlist.apply_persisted_state(
            self._settings.playlist_repeat(),
            self._settings.playlist_shuffle(),
        )
        # Geometry first: restoreState() sizes the dock relative to the window,
        # so the window must already be its saved size or the dock is clamped
        # to its minimum.
        geometry = self._settings.window_geometry()
        if geometry:
            self.restoreGeometry(geometry)
        state = self._settings.window_state()
        if state:
            self.restoreState(state)
        else:
            self._playlist_dock.hide()
        visible = self._playlist_dock.isVisible()
        self._playlist_act.setChecked(visible)
        self._pl_btn.setChecked(visible)

    def _save_playlist_ui_state(self):
        # In full screen the dock is force-hidden; save the user's real choice.
        if self.isFullScreen() and self._dock_visible_before_fs:
            self._playlist_dock.setVisible(True)
        self._settings.set_window_geometry(self.saveGeometry())
        self._settings.set_window_state(self.saveState())
        self._settings.set_playlist_repeat(self._playlist.repeat_mode())
        self._settings.set_playlist_shuffle(self._playlist.shuffle())

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                self._on_window_minimized()
            else:
                self._on_window_restored()
        super().changeEvent(event)

    def _on_window_minimized(self):
        vw = self.video_widget
        pause, suspend_walk = self._minimize_pause.on_minimized(
            is_playing=vw.is_playing(), is_walking=self._fw_timer.isActive())
        if suspend_walk:
            # Stop the timer only — the ◀◀/▶▶ buttons stay checked so the
            # walk visibly resumes on restore.
            self._fw_timer.stop()
        if pause:
            vw.pause()

    def _on_window_restored(self):
        resume_play, resume_walk = self._minimize_pause.on_restored(
            is_playing=self.video_widget.is_playing())
        if not self.video_widget.current_path:
            return
        if resume_walk:
            self._fw_timer.start(int(self._control_bar.current_frame_interval_ms()))
        elif resume_play:
            self.video_widget.play()

    def closeEvent(self, event):
        self._save_playlist_ui_state()
        self._thumb_shutdown.emit()
        self._thumb_thread.quit()
        self._thumb_thread.wait(3000)
        self._playlist.shutdown()
        super().closeEvent(event)

    # ------------------------------------------------------------------ #
    # Status bar
    # ------------------------------------------------------------------ #

    def _update_status_bar(self):
        if not self.video_widget.current_path:
            return
        name = os.path.basename(self.video_widget.current_path)
        self._filename_label.setText(name)
        vw = self.video_widget
        info = vw.media_info()
        w, h = vw.video_size()
        parts = media_info.status_parts(
            info['file_format'], info['track_list'], vw.current_path, w, h, vw.fps())
        self._media_label.setText('  ·  '.join(parts))

    def _media_tooltip_html(self) -> str:
        """Detailed info for the status-bar tooltip, computed on hover."""
        vw = self.video_widget
        path = vw.current_path
        if not path:
            return ''
        info = vw.media_info()
        try:
            size = os.path.getsize(path)
        except OSError:
            size = None
        try:
            protected = vmde.is_vmde(path)
        except Exception:
            protected = False
        rows = media_info.tooltip_rows(
            path=path, file_size=size, protected=protected, **info)
        cells = ''.join(
            f'<tr><td style="padding-right:10px"><b>{html.escape(k)}</b></td>'
            f'<td>{html.escape(str(v))}</td></tr>'
            for k, v in rows)
        return f'<table cellspacing="0">{cells}</table>'
