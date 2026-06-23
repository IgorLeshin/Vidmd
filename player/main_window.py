import ctypes
import os

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QAction, QFileDialog, QLabel, QStatusBar, QShortcut, QDialog
)

from player.video_widget import VideoWidget
from player.control_bar import ControlBar
from player.frame_saver import FrameSaver
from player.settings import AppSettings, SettingsDialog
from player.theme import apply as apply_theme
from player import debug_log

VIDEO_FILTER = (
    'Video Files (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm '
    '*.ts *.m2ts *.m4v *.3gp *.ogv *.mpg *.mpeg);;All Files (*)'
)

_KNOWN_VIDEO_EXTS = frozenset({
    '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm',
    '.ts', '.m2ts', '.m4v', '.3gp', '.ogv', '.mpg', '.mpeg',
    '.m2v', '.mts', '.vob', '.rm', '.rmvb', '.divx', '.xvid',
})


def _probe_video_content(path: str) -> bool:
    import mimetypes
    mime, _ = mimetypes.guess_type(path)
    if mime and mime.startswith('video/'):
        return True
    try:
        with open(path, 'rb') as f:
            h = f.read(16)
        n = len(h)
        if n >= 8 and h[4:8] in (b'ftyp', b'wide', b'mdat', b'moov'):
            return True  # MP4 / MOV / M4V
        if n >= 4 and h[:4] == b'\x1a\x45\xdf\xa3':
            return True  # MKV / WebM
        if n >= 12 and h[:4] == b'RIFF' and h[8:12] == b'AVI ':
            return True  # AVI
        if n >= 4 and h[:4] in (b'\x00\x00\x01\xba', b'\x00\x00\x01\xb3'):
            return True  # MPEG-PS / MPEG video
        if n >= 4 and h[:4] == b'FLV\x01':
            return True  # FLV
        if n >= 4 and h[:4] == b'\x30\x26\xb2\x75':
            return True  # WMV / ASF
    except OSError:
        pass
    return False


class MainWindow(QMainWindow):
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
            initial_always_on_top=self._settings.always_on_top(),
            initial_speeds=self._settings.speeds(),
        )
        layout.addWidget(self._control_bar)

        # Frame saver (captures via the mpv handle the widget owns)
        self._frame_saver = FrameSaver(self.video_widget, parent=self)

        # Status bar
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._filename_label = QLabel('No file loaded')
        self._resolution_label = QLabel('')
        self._fps_label = QLabel('')
        self._status_bar.addWidget(self._filename_label, 1)
        self._status_bar.addPermanentWidget(self._resolution_label)
        self._status_bar.addPermanentWidget(self._fps_label)

        self._build_menus()
        self._bind_signals()
        self._bind_shortcuts()

        # Apply saved volume to VLC after everything is wired
        self.video_widget.set_volume(self._settings.volume())

    # ------------------------------------------------------------------ #
    # Menus
    # ------------------------------------------------------------------ #

    def _build_menus(self):
        mb = self.menuBar()

        file_menu = mb.addMenu('&File')
        open_act = QAction('&Open...', self)
        open_act.setShortcut('Ctrl+O')
        open_act.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_act)
        file_menu.addSeparator()
        exit_act = QAction('E&xit', self)
        exit_act.setShortcut('Alt+F4')
        exit_act.triggered.connect(self.close)
        file_menu.addAction(exit_act)

        view_menu = mb.addMenu('&View')
        fs_act = QAction('&Full Screen', self)
        fs_act.setShortcut('F11')
        fs_act.triggered.connect(self.toggle_fullscreen)
        view_menu.addAction(fs_act)
        view_menu.addSeparator()
        settings_act = QAction('&Settings...', self)
        settings_act.triggered.connect(self._open_settings)
        view_menu.addAction(settings_act)

    # ------------------------------------------------------------------ #
    # Signal wiring
    # ------------------------------------------------------------------ #

    def _bind_signals(self):
        vw = self.video_widget
        cb = self._control_bar

        # VLC events → UI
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
        cb.prev_frame_clicked.connect(vw.prev_frame)
        cb.next_frame_clicked.connect(vw.next_frame)
        cb.save_frame_clicked.connect(lambda: self._frame_saver.save_frame(self))
        cb.seeked.connect(vw.seek_to_position)
        cb.volume_changed.connect(self._on_volume_changed)
        cb.mute_toggled.connect(vw.toggle_mute)
        cb.speed_changed.connect(vw.set_rate)
        cb.log_toggled.connect(self._on_log_toggled)
        cb.always_on_top_toggled.connect(self._on_always_on_top_toggled)

        # Frame saver feedback
        self._frame_saver.save_complete.connect(
            lambda p: self._status_bar.showMessage(
                f'Saved: {os.path.basename(p)}', 4000))
        self._frame_saver.save_failed.connect(
            lambda msg: self._status_bar.showMessage(f'Error: {msg}', 5000))

    # ------------------------------------------------------------------ #
    # Keyboard shortcuts (QShortcut — work even when video surface is focused)
    # ------------------------------------------------------------------ #

    def _bind_shortcuts(self):
        def sc(key, slot):
            QShortcut(QKeySequence(key), self).activated.connect(slot)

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
        """Video reached end of file — stop polling but keep UI interactive so
        the user can press Play to replay or seek back into the video."""
        self.video_widget.stop_polling()
        self._control_bar.set_playing_state(False)
        duration = self.video_widget.duration_ms()
        if duration > 0:
            self._control_bar.update_position(duration, duration)

    def _on_stopped(self):
        self.video_widget.stop_polling()
        self._control_bar.set_playing_state(False)
        # Only tear down the UI when there is no current file (i.e. an explicit
        # Stop was requested via video_widget.stop() which clears current_path).
        # A Stopped event that arrives while a new file is loading must not
        # overwrite the already-set filename / progress.
        if not self.video_widget.current_path:
            self._control_bar.reset()
            self._filename_label.setText('No file loaded')
            self._resolution_label.setText('')
            self._fps_label.setText('')

    def _on_stop_requested(self):
        self.video_widget.stop()

    def _on_error(self):
        self._status_bar.showMessage('Playback error', 5000)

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
        path = debug_log.logger.set_enabled(on)
        if on and path:
            debug_log.log('logging enabled; file=%s' % self.video_widget.current_path)
            self._status_bar.showMessage('Logging to: %s' % path, 8000)
        else:
            self._status_bar.showMessage('Logging stopped', 4000)

    def _toggle_play_pause(self):
        if self.video_widget.is_playing():
            self.video_widget.pause()
        else:
            self.video_widget.play()

    # ------------------------------------------------------------------ #
    # File open
    # ------------------------------------------------------------------ #

    def open_file_dialog(self):
        start_dir = self._settings.last_directory()
        path, _ = QFileDialog.getOpenFileName(
            self, 'Open Video File', start_dir, VIDEO_FILTER
        )
        if path:
            self._settings.set_last_directory(os.path.dirname(path))
            self.video_widget.open_file(path)

    # ------------------------------------------------------------------ #
    # Drag & Drop
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if not urls:
            return
        path = urls[0].toLocalFile()
        if not path:
            return

        ext = os.path.splitext(path)[1].lower()
        demuxer_format = None

        if ext not in _KNOWN_VIDEO_EXTS:
            if _probe_video_content(path):
                pass  # magic bytes confirm video
            elif ext in ('.m', '.mp'):
                demuxer_format = 'mp4'  # treat as MP4 per requirement
            else:
                self._status_bar.showMessage(
                    f'Файл не распознан как видео: {os.path.basename(path)}', 4000)
                event.ignore()
                return

        self._settings.set_last_directory(os.path.dirname(path))
        self.video_widget.open_file(path, demuxer_format=demuxer_format)
        event.acceptProposedAction()

    # ------------------------------------------------------------------ #
    # Fullscreen
    # ------------------------------------------------------------------ #

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            self.showFullScreen()
            self.menuBar().hide()
            self.statusBar().hide()

    def _exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.menuBar().show()
            self.statusBar().show()

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #

    def _open_settings(self):
        dlg = SettingsDialog(self._settings, parent=self)
        if dlg.exec_() == QDialog.Accepted:
            self._control_bar.set_speeds(self._settings.speeds())

    # ------------------------------------------------------------------ #
    # Status bar
    # ------------------------------------------------------------------ #

    def _update_status_bar(self):
        if not self.video_widget.current_path:
            return
        name = os.path.basename(self.video_widget.current_path)
        self._filename_label.setText(name)
        w, h = self.video_widget.video_size()
        if w > 0 and h > 0:
            self._resolution_label.setText(f'{w}×{h}')
        fps = self.video_widget.fps()
        if fps:
            self._fps_label.setText(f'{fps:.3f} FPS')
