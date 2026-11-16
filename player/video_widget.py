import math
import time

import mpv
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QPoint
from PyQt5.QtGui import QOpenGLContext
from PyQt5.QtWidgets import QOpenGLWidget, QSizePolicy

from player.debug_log import log
from player import vmde_stream


# ---------------------------------------------------------------------------
# Rendering: we use libmpv's render API (vo=libmpv) to draw into a QOpenGLWidget
# instead of embedding a native player window. This keeps the widget a normal
# Qt widget, so ALL mouse/keyboard events reach Qt directly (no WndProc hijack
# like libVLC). Zoom/pan use mpv's vo-level video-zoom / video-pan-x / -pan-y,
# which always preserve aspect ratio — no crop-geometry distortion.
# ---------------------------------------------------------------------------


def _get_proc_address(_ctx, name):
    """OpenGL function loader mpv calls during render-context init."""
    glctx = QOpenGLContext.currentContext()
    if glctx is None:
        return 0
    if isinstance(name, bytes):
        name = name.decode('utf-8')
    addr = glctx.getProcAddress(name.encode('utf-8'))
    return int(addr) if addr else 0


class _MpvBridge(QObject):
    """mpv property/event callbacks fire on mpv's internal threads. As with the
    old VLC bridge, those callbacks may only emit() — never touch GL or the
    widget — so work happens on the Qt main thread via queued signal delivery."""
    playing = pyqtSignal()
    paused = pyqtSignal()
    stopped = pyqtSignal()
    end_reached = pyqtSignal()
    error = pyqtSignal()
    length_changed = pyqtSignal()


class VideoWidget(QOpenGLWidget):
    position_updated = pyqtSignal(int)   # current position in ms
    double_clicked = pyqtSignal()
    _need_update = pyqtSignal()          # mpv render thread → GUI thread repaint

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        # Keep this small: QMainWindow treats the central widget's minimum size
        # as a hard floor when positioning the playlist-dock separator. A large
        # value starves the separator of travel (it can appear "stuck" until the
        # whole window is enlarged).
        self.setMinimumSize(160, 90)

        self.current_path: str = ''

        # Zoom / pan state. _zoom is a linear factor (1.0 .. 8.0); mpv wants a
        # log2 scale (video-zoom). pan is in fractions of the window size, which
        # is exactly mpv's video-pan-x / video-pan-y unit.
        self._zoom: float = 1.0
        self._pan_x: float = 0.0
        self._pan_y: float = 0.0
        # When True, open_file() keeps the current zoom / pan instead of
        # resetting it (the ⊕ corner button; session-only, off at startup).
        self._keep_zoom: bool = False
        self._drag_start: QPoint = None

        # Frame-step state. Frame stepping (esp. backward) goes through
        # command_async so the Qt thread never blocks inside libmpv. A single
        # step may be in flight at a time; further requests (auto-repeat / fast
        # clicking) are dropped until it completes, which prevents the GUI from
        # freezing when back-steps arrive faster than mpv can service them.
        self._step_in_flight: bool = False
        self._step_started: float = 0.0
        self._step_cmd: str = ''  # last issued command, for watchdog reporting

        # Cached media info (filled by property observers). These are written
        # from mpv's internal threads and read from the Qt thread — plain int/
        # bool/float assignments are atomic under the GIL, so no lock needed.
        # Crucially, caching `time-pos`, `pause`, and `idle-active` here means
        # the Qt thread NEVER issues a blocking mpv get_property in the hot path
        # (position polling, frame-step logging, play/pause checks). A blocking
        # get on the Qt thread can deadlock against the render path: during an
        # expensive backward frame-step (seek + re-decode under zoom/hwdec) mpv
        # core waits for paintGL to consume the frame, while the Qt thread waits
        # inside get_property — neither can proceed and the whole UI freezes.
        self._duration_ms: int = 0
        self._video_w: int = 0
        self._video_h: int = 0
        self._fps: float = 0.0
        self._position_ms: int = 0
        self._paused: bool = True
        self._idle: bool = True
        # Status-bar / tooltip info (see player/media_info.py). Whole-object
        # replacement from the observer thread — atomic under the GIL.
        self._file_format: str = ''
        self._track_list: list = []
        self._video_params: dict = {}
        self._frame_drops: int = 0
        self._decoder_drops: int = 0

        self._bridge = _MpvBridge(self)

        self._mpv = mpv.MPV(
            vo='libmpv',
            hwdec='no',
            gpu_dumb_mode='yes',
            keep_open='yes',          # pause at EOF instead of unloading
            idle='yes',               # stay alive with no file loaded
            osc=False,
            osd_level=0,
            input_default_bindings=False,
            input_vo_keyboard=False,
            input_cursor=False,
            cursor_autohide='no',
        )
        vmde_stream.register(self._mpv)   # vidmd:// — protected .vmde files
        self._ctx = None  # MpvRenderContext, created in initializeGL
        self._proc_addr = mpv.MpvGlGetProcAddressFn(_get_proc_address)

        self._need_update.connect(self.update)
        self._wire_observers()

        # Position polling (mpv time-pos is accurate; a timer keeps the UI in
        # sync without flooding the GUI thread from mpv's callback thread).
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(100)
        self._poll_timer.timeout.connect(self._poll_position)

        # Watchdog: fires every 500 ms to log stuck frame-step even when user
        # has stopped pressing buttons (the reactive watchdog in _frame_step
        # only triggers on the *next* press, missing the frozen-state case).
        self._step_stuck_timer = QTimer(self)
        self._step_stuck_timer.setInterval(500)
        self._step_stuck_timer.timeout.connect(self._check_step_stuck)
        self._step_stuck_timer.start()

    # ------------------------------------------------------------------ #
    # mpv observers (run on mpv threads — emit only)
    # ------------------------------------------------------------------ #

    def _wire_observers(self):
        m = self._mpv

        @m.property_observer('pause')
        def _on_pause(_name, value):
            if value is None:
                return
            self._paused = bool(value)
            if value:
                self._bridge.paused.emit()
            else:
                self._bridge.playing.emit()

        @m.property_observer('eof-reached')
        def _on_eof(_name, value):
            if value:
                self._bridge.end_reached.emit()

        @m.property_observer('idle-active')
        def _on_idle(_name, value):
            self._idle = bool(value)
            if value:
                self._bridge.stopped.emit()

        @m.property_observer('time-pos')
        def _on_time_pos(_name, value):
            # Fires on an mpv thread whenever playback position changes (incl.
            # after each frame-step while paused). Cache it so the Qt thread can
            # read the position without a blocking get_property — see __init__.
            self._position_ms = int(value * 1000) if value is not None else 0

        @m.property_observer('duration')
        def _on_duration(_name, value):
            self._duration_ms = int(value * 1000) if value else 0
            self._bridge.length_changed.emit()

        @m.property_observer('dwidth')
        def _on_w(_name, value):
            if value:
                self._video_w = int(value)
                self._bridge.length_changed.emit()

        @m.property_observer('dheight')
        def _on_h(_name, value):
            if value:
                self._video_h = int(value)
                self._bridge.length_changed.emit()

        @m.property_observer('container-fps')
        def _on_fps(_name, value):
            if value:
                self._fps = float(value)

        @m.property_observer('file-format')
        def _on_file_format(_name, value):
            self._file_format = value or ''
            self._bridge.length_changed.emit()

        @m.property_observer('track-list')
        def _on_track_list(_name, value):
            self._track_list = list(value or [])
            self._bridge.length_changed.emit()

        @m.property_observer('video-params')
        def _on_video_params(_name, value):
            self._video_params = dict(value or {})

        @m.property_observer('frame-drop-count')
        def _on_frame_drops(_name, value):
            self._frame_drops = int(value or 0)

        @m.property_observer('decoder-frame-drop-count')
        def _on_decoder_drops(_name, value):
            self._decoder_drops = int(value or 0)

    # ------------------------------------------------------------------ #
    # OpenGL / mpv render
    # ------------------------------------------------------------------ #

    def initializeGL(self):
        self._ctx = mpv.MpvRenderContext(
            self._mpv, 'opengl',
            opengl_init_params={'get_proc_address': self._proc_addr},
        )
        # Called from mpv's render thread: just ask the GUI thread to repaint.
        self._ctx.update_cb = lambda: self._need_update.emit()

    def paintGL(self):
        ctx = self._ctx
        if ctx is None:
            return
        ratio = self.devicePixelRatioF()
        w = max(1, int(round(self.width() * ratio)))
        h = max(1, int(round(self.height() * ratio)))
        fbo = self.defaultFramebufferObject()
        ctx.render(flip_y=True, opengl_fbo={'w': w, 'h': h, 'fbo': fbo})

    # ------------------------------------------------------------------ #
    # Playback controls
    # ------------------------------------------------------------------ #

    def open_file(self, path: str, demuxer_format: str = None, start_ms: int = None):
        self.current_path = path
        if not self._keep_zoom:
            self._zoom = 1.0
            self._pan_x = 0.0
            self._pan_y = 0.0
        self._video_w = 0
        self._video_h = 0
        self._fps = 0.0
        self._duration_ms = 0
        self._position_ms = 0
        self._file_format = ''
        self._track_list = []
        self._video_params = {}
        log('open_file(%s) demuxer=%s start_ms=%s' % (path, demuxer_format, start_ms))
        self._apply_view()
        try:
            opts = []
            if demuxer_format:
                opts.append(f'demuxer-lavf-format={demuxer_format}')
            if start_ms:
                opts.append(f'start={start_ms / 1000.0:.3f}')
            uri = vmde_stream.mpv_path(path)
            if opts:
                self._mpv.command('loadfile', uri, 'replace', 0, ','.join(opts))
            else:
                self._mpv.play(uri)
            self._mpv.pause = False
        except Exception as e:
            log('open_file error: %r' % e)
            self._bridge.error.emit()
            return
        # The `pause` property observer doesn't fire when mpv was idle with
        # pause=False (no property change), so `_on_playing` would never be
        # called. Emit directly here to guarantee UI updates on every file open.
        self._bridge.playing.emit()

    def play(self):
        try:
            self._mpv.pause = False
        except Exception:
            pass

    def pause(self):
        try:
            self._mpv.pause = True
        except Exception:
            pass

    def stop(self):
        self.current_path = ''
        try:
            self._mpv.command('stop')
        except Exception:
            pass
        self._bridge.stopped.emit()

    def next_frame(self):
        self._frame_step('frame-step')

    def prev_frame(self):
        self._frame_step('frame-back-step')

    def _check_step_stuck(self):
        """Qt-side watchdog: logs if a frame-step has been in flight > 500 ms
        without completing, even when the user has stopped pressing buttons."""
        if not self._step_in_flight:
            return
        elapsed = (time.monotonic() - self._step_started) * 1000.0
        if elapsed > 500:
            log('frame-step STUCK-WATCH: cmd=%s elapsed=%.0fms zoom=%.3f'
                % (self._step_cmd, elapsed, self._zoom))

    def _frame_step(self, cmd: str):
        # frame-back-step in particular involves a backward seek + re-decode and
        # can take tens of ms; running it synchronously on the Qt thread (and
        # piling up under key auto-repeat) froze the UI. Issue it async and let
        # at most one step be outstanding.
        log('frame-step called %s in_flight=%s zoom=%.3f pos=%dms'
            % (cmd, self._step_in_flight, self._zoom, self.position_ms()))

        if self._step_in_flight:
            stuck = time.monotonic() - self._step_started
            if stuck < 2.0:
                log('frame-step DROP %s (prev=%s in_flight %.0fms)'
                    % (cmd, self._step_cmd, stuck * 1000))
                return
            # Watchdog: a previous step never reported completion. Don't lock the
            # feature out forever — log it (this is the smoking gun if mpv wedges)
            # and allow a new step.
            log('frame-step WATCHDOG: %s never completed (%.0fms), forcing new'
                % (self._step_cmd, stuck * 1000))
        self._step_in_flight = True
        self._step_started = time.monotonic()
        self._step_cmd = cmd
        log('frame-step ISSUE %s zoom=%.3f pos=%dms' % (cmd, self._zoom, self.position_ms()))
        try:
            self._mpv.command_async(cmd, callback=self._on_step_done)
        except Exception as e:
            self._step_in_flight = False
            log('frame-step EXCEPTION %s: %r' % (cmd, e))

    def _on_step_done(self, error, result):
        # Runs on mpv's event thread: only thread-safe work (logging + flag).
        elapsed = (time.monotonic() - self._step_started) * 1000.0
        was_in_flight = self._step_in_flight
        self._step_in_flight = False
        if not was_in_flight:
            log('frame-step done UNEXPECTED (flag already clear) cmd=%s after %.1fms: error=%r'
                % (self._step_cmd, elapsed, error))
        elif error:
            log('frame-step done ERROR cmd=%s after %.1fms: %r'
                % (self._step_cmd, elapsed, error))
        else:
            log('frame-step done OK cmd=%s %.1fms zoom=%.3f'
                % (self._step_cmd, elapsed, self._zoom))

    def seek_to_position(self, ms: int):
        log('seek abs %dms' % ms)
        try:
            self._mpv.command_async('seek', ms / 1000.0, 'absolute', 'exact')
        except Exception as e:
            log('seek abs error: %r' % e)

    def seek_forward(self, ms: int):
        log('seek fwd %dms' % ms)
        try:
            self._mpv.command_async('seek', ms / 1000.0, 'relative', 'exact')
        except Exception as e:
            log('seek fwd error: %r' % e)

    def seek_backward(self, ms: int):
        log('seek bwd %dms' % ms)
        try:
            self._mpv.command_async('seek', -ms / 1000.0, 'relative', 'exact')
        except Exception as e:
            log('seek bwd error: %r' % e)

    def set_volume(self, v: int):
        try:
            self._mpv.volume = max(0, min(100, int(v)))
        except Exception:
            pass

    def toggle_mute(self):
        try:
            self._mpv.mute = not self._mpv.mute
        except Exception:
            pass

    def set_rate(self, rate: float):
        try:
            self._mpv.speed = float(rate)
        except Exception:
            pass

    def set_ab_loop(self, a_ms: int, b_ms: int):
        try:
            self._mpv.ab_loop_a = a_ms / 1000.0
            self._mpv.ab_loop_b = b_ms / 1000.0
        except Exception:
            pass

    def clear_ab_loop(self):
        try:
            self._mpv.ab_loop_a = 'no'
            self._mpv.ab_loop_b = 'no'
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # State queries (used by MainWindow / FrameSaver)
    # ------------------------------------------------------------------ #

    def is_playing(self) -> bool:
        # Read cached observer state — no blocking mpv get_property on the Qt
        # thread (see __init__ for the deadlock this avoids).
        return not self._paused and not self._idle

    def duration_ms(self) -> int:
        return self._duration_ms

    def position_ms(self) -> int:
        # Cached by the time-pos observer; never a blocking mpv read on the Qt
        # thread (see __init__ for the deadlock this avoids).
        return self._position_ms

    def video_size(self):
        return self._video_w, self._video_h

    def fps(self) -> float:
        return self._fps

    def media_info(self) -> dict:
        """Cached mpv property snapshots for the status bar / tooltip.
        Never touches mpv (no blocking get_property on the Qt thread)."""
        return {
            'file_format': self._file_format,
            'track_list': self._track_list,
            'video_params': self._video_params,
            'duration_ms': self._duration_ms,
            'frame_drops': self._frame_drops,
            'decoder_drops': self._decoder_drops,
        }

    def get_mpv(self):
        return self._mpv

    # ------------------------------------------------------------------ #
    # Position polling
    # ------------------------------------------------------------------ #

    def start_polling(self):
        self._poll_timer.start()

    def stop_polling(self):
        self._poll_timer.stop()

    def _poll_position(self):
        self.position_updated.emit(self.position_ms())

    # ------------------------------------------------------------------ #
    # Zoom / pan
    # ------------------------------------------------------------------ #

    def set_keep_zoom(self, on: bool):
        # Only affects the next open_file(); the current view is left as is.
        self._keep_zoom = bool(on)
        log('keep_zoom=%s' % self._keep_zoom)

    def reset_zoom(self):
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._apply_view()

    def _apply_view(self):
        z = math.log2(self._zoom) if self._zoom > 0 else 0.0
        try:
            self._mpv.video_zoom = z
            self._mpv.video_pan_x = self._pan_x
            self._mpv.video_pan_y = self._pan_y
        except Exception:
            pass
        self.setCursor(Qt.OpenHandCursor if (self._zoom > 1.0 and
                       self._drag_start is None) else Qt.ArrowCursor)
        log('view: zoom=%.3f (vz=%.3f) pan=(%.4f,%.4f)'
            % (self._zoom, z, self._pan_x, self._pan_y))

    def _clamp_pan(self):
        # The scaled video may be moved until its edge meets the window edge.
        # Half the overflow (in window fractions) is ~(zoom-1)/2 along the axis
        # where the fitted video fills the window; use it as a simple symmetric
        # bound so the picture can't be dragged off-screen entirely.
        m = max(0.0, (self._zoom - 1.0) / 2.0)
        self._pan_x = max(-m, min(m, self._pan_x))
        self._pan_y = max(-m, min(m, self._pan_y))

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        log('wheel: delta=%d pos=(%d,%d) widget=%dx%d zoom=%.3f'
            % (delta, event.x(), event.y(), self.width(), self.height(), self._zoom))
        if delta == 0:
            return

        old = self._zoom
        if delta > 0:
            self._zoom = min(8.0, self._zoom * 1.25)
        else:
            self._zoom = max(1.0, self._zoom / 1.25)
        if self._zoom == old:
            return

        if self._zoom <= 1.0:
            self._pan_x = 0.0
            self._pan_y = 0.0
        else:
            # Keep the point under the cursor fixed. With screen position
            #   s = center + pan*W + zoom * d   (d = anchored content offset),
            # solving for the new pan that preserves s gives:
            #   pan' = pan + (1 - zoom'/zoom) * (u - pan)
            # where u is the cursor offset from center as a window fraction.
            w = self.width() or 1
            h = self.height() or 1
            ux = (event.x() - w / 2.0) / w
            uy = (event.y() - h / 2.0) / h
            k = 1.0 - self._zoom / old
            self._pan_x += k * (ux - self._pan_x)
            self._pan_y += k * (uy - self._pan_y)
            self._clamp_pan()

        self._apply_view()

    def mousePressEvent(self, event):
        log('mousePress: button=%s pos=(%d,%d) zoom=%.3f'
            % (event.button(), event.x(), event.y(), self._zoom))
        if event.button() == Qt.LeftButton and self._zoom > 1.0:
            self._drag_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None:
            dx = event.x() - self._drag_start.x()
            dy = event.y() - self._drag_start.y()
            self._drag_start = event.pos()
            w = self.width() or 1
            h = self.height() or 1
            # Dragging moves the picture with the cursor: pan in window fractions.
            self._pan_x += dx / w
            self._pan_y += dy / h
            self._clamp_pan()
            self._apply_view()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_start is not None:
            self._drag_start = None
            self.setCursor(Qt.OpenHandCursor if self._zoom > 1.0 else Qt.ArrowCursor)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()

    # ------------------------------------------------------------------ #
    # Teardown
    # ------------------------------------------------------------------ #

    def closeEvent(self, event):
        try:
            if self._ctx is not None:
                self._ctx.free()
                self._ctx = None
            self._mpv.terminate()
        except Exception:
            pass
        super().closeEvent(event)
