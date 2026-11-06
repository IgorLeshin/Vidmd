import threading

import mpv
from PyQt5.QtCore import QObject, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QImage

from player import debug_log
from player import vmde_stream


class ThumbnailWorker(QObject):
    thumbnail_ready = pyqtSignal(int, QImage)   # (requested_ms, image)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mpv = None
        self._thumb_w = 240
        self._thumb_h = 135
        self._pending_ms: int | None = None
        self._seek_done = threading.Event()
        self._busy = False
        self._debounce_timer: QTimer | None = None

    @pyqtSlot()
    def _init_timer(self):
        """Create debounce QTimer on the worker thread (connected to QThread.started)."""
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._process_pending)

    @pyqtSlot(str, int, int)
    def set_file(self, path: str, thumb_w: int, thumb_h: int):
        if self._debounce_timer:
            self._debounce_timer.stop()
        self._pending_ms = None
        self._thumb_w = thumb_w
        self._thumb_h = thumb_h
        self._close_mpv()
        if path:
            self._open_mpv(path)

    @pyqtSlot(int)
    def request_thumbnail(self, ms: int):
        if self._mpv is None or self._debounce_timer is None:
            return
        self._pending_ms = ms
        # Fire immediately when idle; collect rapid movements into 30 ms window when busy
        self._debounce_timer.start(0 if not self._busy else 30)

    @pyqtSlot()
    def shutdown(self):
        if self._debounce_timer:
            self._debounce_timer.stop()
        self._close_mpv()

    # ------------------------------------------------------------------ #

    def _open_mpv(self, path: str):
        try:
            m = mpv.MPV(
                vo='null',
                ao='null',
                idle='yes',
                keep_open='yes',
                pause=True,
                input_default_bindings=False,
                input_vo_keyboard=False,
                input_cursor=False,
            )
            vmde_stream.register(m)   # vidmd:// — protected .vmde files
            self._mpv = m

            @m.event_callback('playback-restart')
            def _on_restart(event):
                self._seek_done.set()

            m.play(vmde_stream.mpv_path(path))
        except Exception as e:
            debug_log.log('ThumbnailWorker._open_mpv: %r' % e)
            self._mpv = None

    def _close_mpv(self):
        if self._mpv is not None:
            try:
                self._mpv.terminate()
            except Exception:
                pass
            self._mpv = None

    def _process_pending(self):
        if self._pending_ms is None or self._busy or self._mpv is None:
            return
        ms = self._pending_ms
        self._pending_ms = None
        self._busy = True
        try:
            self._seek_done.clear()
            self._mpv.command('seek', ms / 1000.0, 'absolute', 'keyframes')
            if self._seek_done.wait(timeout=2.0):
                res = self._mpv.command('screenshot-raw', 'video')
                if isinstance(res, dict) and 'data' in res:
                    img = self._build_qimage(res)
                    if img is not None and not img.isNull():
                        self.thumbnail_ready.emit(ms, img)
        except Exception as e:
            debug_log.log('ThumbnailWorker._process_pending: %r' % e)
        finally:
            self._busy = False
            if self._pending_ms is not None and self._debounce_timer:
                self._debounce_timer.start(30)

    def _build_qimage(self, res: dict):
        try:
            data = bytes(res['data'])
            w, h, stride = res['w'], res['h'], res['stride']
            # bgr0 bytes (B,G,R,0) match Qt's Format_ARGB32 layout on little-endian.
            # convertToFormat(RGB32) promotes A=0 to A=0xFF (opaque).
            img = QImage(data, w, h, stride, QImage.Format_ARGB32)
            img = img.convertToFormat(QImage.Format_RGB32)
            return img.scaled(self._thumb_w, self._thumb_h,
                              Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception as e:
            debug_log.log('ThumbnailWorker._build_qimage: %r' % e)
            return None
