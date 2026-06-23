import os
import time
import vlc
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QPoint
from PyQt5.QtWidgets import QWidget, QSizePolicy, QVBoxLayout

from player import debug_log
from player.debug_log import log


# Frame-accurate navigation on a paused libVLC player, the hard-won facts
# (confirmed by logging on real H.264 files):
#   * get_time() while paused does NOT track frame stepping — it reports the
#     timestamp of the last decoded *keyframe*, so it cannot be used to know the
#     current frame. We therefore track the current frame ourselves as an int.
#   * set_time() while paused can only land on a *keyframe*; it cannot position
#     to an arbitrary inter-frame. So seeking to "frame N" lands on the keyframe
#     at or before N, never N itself.
#   * Native next_frame() is the ONLY reliable primitive: it decodes exactly one
#     frame forward and repaints. It never thrashes the decoder.
# Hence: forward stepping = native next_frame(); backward / jump = seek to the
# keyframe before the target, then decode forward with next_frame() until we
# reach the target frame.
OP_COOLDOWN_MS = 130        # min gap before a fresh scheduled operation starts
SEEK_SETTLE_MS = 140        # wait after set_time() before reading the landed keyframe
DECODE_STEP_MS = 22         # spacing between forward-decode next_frame() calls
MAX_DECODE_FRAMES = 600     # safety cap on a single forward-decode span


class _VLCHost(QWidget):
    """Native child window that VLC renders into.

    VLC subclasses the WndProc of whatever HWND it is given, which would block
    all Qt mouse/keyboard events on that widget.  By isolating VLC in a
    dedicated child we keep the parent VideoWidget's WndProc untouched, so Qt
    events (wheel, mouse, keyboard) reach VideoWidget normally.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setAttribute(Qt.WA_PaintOnScreen, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setStyleSheet('background: black;')

    def paintEngine(self):
        # VLC paints into this native window directly; Qt must not. Returning
        # None suppresses the "QWidget::paintEngine: Should no longer be called"
        # warning that WA_PaintOnScreen otherwise triggers.
        return None


class _VLCBridge(QObject):
    playing = pyqtSignal()
    paused = pyqtSignal()
    stopped = pyqtSignal()
    end_reached = pyqtSignal()
    error = pyqtSignal()
    length_changed = pyqtSignal()


class VideoWidget(QWidget):
    position_updated = pyqtSignal(int)   # current position in ms
    double_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        # Native so this widget owns a real HWND and is the Win32 *parent* of
        # the VLC host. With video_set_mouse_input(False) VLC forwards unhandled
        # mouse messages to that parent HWND, landing them here with proper Qt
        # mouse grab — which is what makes click-drag panning work. NOT
        # WA_PaintOnScreen: we don't paint video here, the child does.
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setStyleSheet('background: black;')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 240)

        # VLC renders into this child; its WndProc is subclassed by VLC while
        # VideoWidget itself stays a normal Qt widget and receives all events.
        self._vlc_host = _VLCHost(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._vlc_host)

        # libvlc writes stale-cache warnings to C stderr; redirect at fd level
        # so they don't pollute the console.
        _devnull = os.open(os.devnull, os.O_WRONLY)
        _old_stderr = os.dup(2)
        os.dup2(_devnull, 2)
        try:
            self._instance = vlc.Instance(['--no-video-title-show', '--no-avcodec-dr'])
        finally:
            os.dup2(_old_stderr, 2)
            os.close(_old_stderr)
            os.close(_devnull)
        self._player = self._instance.media_player_new()

        # Tell VLC NOT to handle mouse/keyboard on its render window. On win32
        # that makes VLC forward those events to the parent of its HWND
        # (the _VLCHost's parent — this VideoWidget), so wheelEvent / mouse drag
        # for zoom & pan actually fire. Without this VLC's subclassed WndProc
        # swallows WM_MOUSEWHEEL entirely.
        self._player.video_set_mouse_input(False)
        self._player.video_set_key_input(False)

        # Bridge: VLC callbacks → Qt signals (must only call emit(), no VLC calls here)
        self._bridge = _VLCBridge(self)
        em = self._player.event_manager()
        em.event_attach(vlc.EventType.MediaPlayerPlaying,
                        lambda e: self._bridge.playing.emit())
        em.event_attach(vlc.EventType.MediaPlayerPaused,
                        lambda e: self._bridge.paused.emit())
        em.event_attach(vlc.EventType.MediaPlayerStopped,
                        lambda e: self._bridge.stopped.emit())
        em.event_attach(vlc.EventType.MediaPlayerEndReached,
                        lambda e: self._bridge.end_reached.emit())
        em.event_attach(vlc.EventType.MediaPlayerEncounteredError,
                        lambda e: self._bridge.error.emit())
        em.event_attach(vlc.EventType.MediaPlayerLengthChanged,
                        lambda e: self._bridge.length_changed.emit())

        # Cache video size internally — VLC returns (0,0) until first frame is rendered
        self._video_w: int = 0
        self._video_h: int = 0
        self._bridge.playing.connect(self._schedule_cache_size)
        self._bridge.length_changed.connect(self._schedule_cache_size)

        # Position polling timer
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(250)
        self._poll_timer.timeout.connect(self._poll_position)

        # Zoom / pan state
        self._zoom: float = 1.0
        self._pan_x: float = 0.0
        self._pan_y: float = 0.0
        self._drag_start: QPoint = None

        # --- Seek / frame-step scheduler ----------------------------------
        # Requests (arrow seeks, progress-bar drags, frame steps) accumulate and
        # are coalesced into a single target frame, then executed one at a time.
        # A multi-stage goto (seek + forward-decode) can span several timers, so
        # _busy guards against starting another operation mid-flight.
        self._pending_seek_delta: int = 0   # ms, +fwd / -back (arrow keys)
        self._pending_seek_abs = None       # ms, absolute target (progress bar)
        self._pending_steps: int = 0        # frames, +fwd / -back
        self._last_op_at: float = 0.0       # monotonic time of last completed op
        self._busy: bool = False            # a goto operation is in flight
        # Current frame index — authoritative while paused. get_time() can't be
        # trusted while paused, so we maintain this ourselves; it is resynced
        # from get_time() only during live playback (see _poll_position).
        self._cur_frame: int = -1
        self._cached_pos_ms: float = -1.0   # for UI; derived from _cur_frame
        # In-flight goto state
        self._goto_target: int = -1
        self._goto_retries: int = 0
        self._decode_steps_left: int = 0
        self._op_timer = QTimer(self)
        self._op_timer.setSingleShot(True)
        self._op_timer.timeout.connect(self._process_pending)

        self.current_path: str = ''

    def attach_vlc(self):
        """Call after show() — winId() is only valid after the window is visible."""
        self._player.set_hwnd(int(self._vlc_host.winId()))

    # ------------------------------------------------------------------ #
    # Video size caching
    # ------------------------------------------------------------------ #

    def _schedule_cache_size(self):
        """Schedule several attempts: VLC needs time after 'playing' to report size."""
        for delay in (150, 400, 800, 1500):
            QTimer.singleShot(delay, self._try_cache_video_size)

    def _try_cache_video_size(self):
        if self._video_w > 0:
            return  # already cached
        try:
            w, h = self._player.video_get_size(0)
            if w > 0 and h > 0:
                self._video_w = w
                self._video_h = h
        except Exception:
            pass

    def _get_video_size(self):
        """Return cached video size, or query VLC if not yet cached."""
        if self._video_w > 0 and self._video_h > 0:
            return self._video_w, self._video_h
        try:
            w, h = self._player.video_get_size(0)
            if w > 0 and h > 0:
                self._video_w = w
                self._video_h = h
                return w, h
        except Exception:
            pass
        return 0, 0

    # ------------------------------------------------------------------ #
    # Playback controls
    # ------------------------------------------------------------------ #

    def open_file(self, path: str):
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._video_w = 0
        self._video_h = 0
        self._cached_pos_ms = -1.0
        self._cur_frame = -1
        self._pending_seek_delta = 0
        self._pending_seek_abs = None
        self._pending_steps = 0
        self._last_op_at = 0.0
        self._busy = False
        self._goto_target = -1
        self._decode_steps_left = 0
        self._op_timer.stop()
        self.current_path = path
        log('open_file(%s)' % path)
        # Defer actual VLC operations to the next event-loop iteration so that
        # any in-flight EndReached → Stopped VLC events finish before stop() is
        # called; calling stop() from within that transition can deadlock.
        QTimer.singleShot(0, lambda: self._start_playback(path))

    def _start_playback(self, path: str):
        if self.current_path != path:
            return  # superseded by a newer open_file call
        self._player.stop()
        media = self._instance.media_new(path)
        self._player.set_media(media)
        self._player.play()

    def play(self):
        if self._player.get_state() == vlc.State.Ended and self.current_path:
            # After end-of-file the player stays in Ended state; play() alone
            # won't restart it — re-set the media so VLC rewinds to the start.
            self._cur_frame = -1
            self._cached_pos_ms = -1.0
            media = self._instance.media_new(self.current_path)
            self._player.set_media(media)
        self._player.play()

    def pause(self):
        self._player.pause()

    def stop(self):
        self._player.stop()
        self.current_path = ''
        self._cached_pos_ms = -1.0
        self._cur_frame = -1
        self._pending_seek_delta = 0
        self._pending_seek_abs = None
        self._pending_steps = 0
        self._busy = False
        self._goto_target = -1
        self._decode_steps_left = 0
        self._op_timer.stop()

    # ------------------------------------------------------------------ #
    # Seek / frame step — all serialized through _process_pending()
    # ------------------------------------------------------------------ #

    def next_frame(self):
        if not self.current_path:
            return
        self._pending_steps += 1
        log('next_frame() request -> pending_steps=%d' % self._pending_steps)
        self._schedule_process()

    def prev_frame(self):
        if not self.current_path:
            return
        self._pending_steps -= 1
        log('prev_frame() request -> pending_steps=%d' % self._pending_steps)
        self._schedule_process()

    def seek_forward(self, ms: int):
        self._pending_seek_delta += ms
        log('seek_forward(%d) -> pending_delta=%d' % (ms, self._pending_seek_delta))
        self._schedule_process()

    def seek_backward(self, ms: int):
        self._pending_seek_delta -= ms
        log('seek_backward(%d) -> pending_delta=%d' % (ms, self._pending_seek_delta))
        self._schedule_process()

    def seek_to_position(self, ms: int):
        """Absolute seek (progress-bar drag). Routed through the same serialized
        queue so a drag's flood of move events is coalesced into one set_time per
        cooldown instead of hammering the decoder."""
        if not self.current_path:
            return
        self._pending_seek_abs = int(ms)
        log('seek_to_position(%d)' % ms)
        self._schedule_process()

    # ------------------------------------------------------------------ #
    # Diagnostics / helpers
    # ------------------------------------------------------------------ #

    def _state_str(self) -> str:
        try:
            st = self._player.get_state()
            playing = self._player.is_playing()
            t = self._player.get_time()
        except Exception as e:
            return 'state-error:%r' % e
        fd = self._frame_dur_ms()
        time_f = (t / fd) if (t >= 0 and fd) else -1
        return ('state=%s playing=%s get_time=%d (frame~%.1f) cur_frame=%d'
                % (st, playing, t, time_f, self._cur_frame))

    def _frame_dur_ms(self) -> float:
        fps = self._player.get_fps() or 25.0
        if fps <= 0:
            fps = 25.0
        return 1000.0 / fps

    def _ensure_cur_frame(self):
        """Make sure _cur_frame is initialized from VLC's clock (only valid to
        read here because we call this from a settled/playing state)."""
        if self._cur_frame < 0:
            t = self._player.get_time()
            self._cur_frame = int(round(t / self._frame_dur_ms())) if t >= 0 else 0

    def _emit_pos(self):
        self._cached_pos_ms = self._cur_frame * self._frame_dur_ms()
        self.position_updated.emit(int(self._cached_pos_ms))

    # ------------------------------------------------------------------ #
    # Request scheduling
    # ------------------------------------------------------------------ #

    def _schedule_process(self):
        """Arm the drain timer, respecting the cooldown and any in-flight op."""
        if self._busy:
            log('  schedule: busy (goto in flight), request queued')
            return
        if self._op_timer.isActive():
            log('  schedule: timer already active, request queued')
            return
        elapsed_ms = (time.monotonic() - self._last_op_at) * 1000.0
        wait = OP_COOLDOWN_MS - elapsed_ms
        wait = int(wait) if wait > 0 else 0
        log('  schedule: arm timer in %d ms (elapsed since last op %.0f ms)'
            % (wait, elapsed_ms))
        self._op_timer.start(wait)

    def _process_pending(self):
        """Coalesce all pending requests into one target frame and go there."""
        if not self.current_path or self._busy:
            return

        elapsed_ms = (time.monotonic() - self._last_op_at) * 1000.0
        if elapsed_ms < OP_COOLDOWN_MS:
            wait = int(OP_COOLDOWN_MS - elapsed_ms) + 5
            log('process: cooldown not met (elapsed %.0f ms), defer %d ms'
                % (elapsed_ms, wait))
            self._op_timer.start(wait)
            return

        playing = self._player.is_playing()

        # A frame step (.,/comma) while playing should pause and step, like a
        # paused step would. Pause now and fall through to the paused path;
        # get_time() is still valid right after pausing, so seed _cur_frame.
        if playing and self._pending_steps != 0:
            t = self._player.get_time()
            if t >= 0:
                self._cur_frame = int(round(t / self._frame_dur_ms()))
            log('process: frame step while playing -> pause')
            self._player.pause()
            playing = False

        # During live playback, get_time() is reliable — handle seeks directly
        # and let the poll keep _cur_frame in sync.
        if playing:
            if self._pending_seek_abs is None and self._pending_seek_delta == 0 \
                    and self._pending_steps == 0:
                return
            t = self._player.get_time()
            base_ms = float(t) if t >= 0 else 0.0
            fd = self._frame_dur_ms()
            if self._pending_seek_abs is not None:
                target_ms = float(self._pending_seek_abs)
            else:
                target_ms = base_ms
            target_ms = max(0.0, target_ms + self._pending_seek_delta
                            + self._pending_steps * fd)
            self._pending_seek_abs = None
            self._pending_seek_delta = 0
            self._pending_steps = 0
            self._cur_frame = int(round(target_ms / fd))
            log('SEEK(playing): set_time(%d)' % int(target_ms))
            self._player.set_time(int(target_ms))
            self._cached_pos_ms = target_ms
            self.position_updated.emit(int(target_ms))
            self._last_op_at = time.monotonic()
            return

        # Paused: work in integer frames.
        self._ensure_cur_frame()
        fd = self._frame_dur_ms()
        target = self._cur_frame
        if self._pending_seek_abs is not None:
            target = int(round(self._pending_seek_abs / fd))
        target += int(round(self._pending_seek_delta / fd))
        target += self._pending_steps
        target = max(0, target)
        self._pending_seek_abs = None
        self._pending_seek_delta = 0
        self._pending_steps = 0

        log('process(paused): cur_frame=%d -> target_frame=%d | %s'
            % (self._cur_frame, target, self._state_str()))

        if target == self._cur_frame:
            log('process: target == current, nothing to do')
            return
        self._goto_frame_paused(target)

    # ------------------------------------------------------------------ #
    # Paused frame navigation
    # ------------------------------------------------------------------ #

    def _goto_frame_paused(self, target: int):
        """Move to `target` frame while paused. Forward = native next_frame();
        backward/jump = seek to the keyframe before target, then decode forward.
        Multi-stage and async, guarded by _busy."""
        self._busy = True
        self._goto_target = target
        self._goto_retries = 0
        if target > self._cur_frame:
            # Pure forward — no seek needed, just decode forward.
            self._decode_steps_left = target - self._cur_frame
            log('GOTO fwd: decode %d frame(s) via next_frame()'
                % self._decode_steps_left)
            self._decode_forward_tick()
        else:
            # Backward/jump — seek to one frame before target (lands on the
            # keyframe at/before it), then decode forward up to target.
            fd = self._frame_dur_ms()
            pre_ms = max(0, int((target - 1) * fd))
            log('GOTO back: set_time(pre=%d) for target_frame=%d' % (pre_ms, target))
            self._player.set_time(pre_ms)
            QTimer.singleShot(SEEK_SETTLE_MS, self._after_seek_settle)

    def _after_seek_settle(self):
        """The set_time() has settled on a keyframe; figure out how many frames
        to decode forward to reach the target, then do it."""
        fd = self._frame_dur_ms()
        t = self._player.get_time()
        landed = int(round(t / fd)) if t >= 0 else (self._goto_target - 1)
        # If get_time() still reports a position at/after the target, the seek
        # hasn't caught up yet (its clock lags) — wait and re-read rather than
        # decode forward (which would jump past the target).
        if landed >= self._goto_target and self._goto_retries < 4:
            self._goto_retries += 1
            log('GOTO back: seek not settled (landed frame %d >= target %d), retry %d'
                % (landed, self._goto_target, self._goto_retries))
            QTimer.singleShot(SEEK_SETTLE_MS, self._after_seek_settle)
            return
        n = self._goto_target - landed
        log('GOTO back: landed get_time=%d (frame~%d), need %d forward step(s)'
            % (t, landed, n))
        if n < 1:
            # Seek overshot the target (rare). Land at least on a rendered frame.
            n = 1
            self._goto_target = landed + 1
        if n > MAX_DECODE_FRAMES:
            log('GOTO back: clamp forward steps %d -> %d' % (n, MAX_DECODE_FRAMES))
            n = MAX_DECODE_FRAMES
            self._goto_target = landed + n
        self._decode_steps_left = n
        self._decode_forward_tick()

    def _decode_forward_tick(self):
        """Decode one frame forward, then schedule the next, until we reach the
        target. The last next_frame() leaves the target frame displayed."""
        if self._decode_steps_left <= 0:
            self._finalize_goto()
            return
        self._player.next_frame()
        self._decode_steps_left -= 1
        QTimer.singleShot(DECODE_STEP_MS,
                          self._finalize_goto if self._decode_steps_left <= 0
                          else self._decode_forward_tick)

    def _finalize_goto(self):
        self._cur_frame = max(0, self._goto_target)
        self._busy = False
        self._last_op_at = time.monotonic()
        self._emit_pos()
        log('GOTO done: cur_frame=%d | %s' % (self._cur_frame, self._state_str()))
        # Pick up anything the user queued while we were busy.
        if (self._pending_seek_abs is not None or self._pending_seek_delta != 0
                or self._pending_steps != 0):
            self._schedule_process()

    def set_volume(self, v: int):
        self._player.audio_set_volume(v)

    def toggle_mute(self):
        self._player.audio_toggle_mute()

    def set_rate(self, r: float):
        self._player.set_rate(r)

    def get_fps(self) -> float:
        return self._player.get_fps() or 25.0

    def get_player(self):
        return self._player

    def get_event_manager(self):
        return self._player.event_manager()

    def reset_zoom(self):
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._apply_crop()

    # ------------------------------------------------------------------ #
    # Position polling
    # ------------------------------------------------------------------ #

    def start_polling(self):
        self._poll_timer.start()

    def stop_polling(self):
        self._poll_timer.stop()

    def _poll_position(self):
        t = self._player.get_time()
        if t < 0:
            return
        if self._player.is_playing():
            # Live playback: VLC's clock is authoritative — resync frame & cache.
            self._cur_frame = int(round(t / self._frame_dur_ms()))
            self._cached_pos_ms = float(t)
            self.position_updated.emit(t)
        elif self._busy:
            # A goto is in flight; it will emit the final position itself.
            return
        elif self._cur_frame >= 0:
            # Paused: get_time() can't be trusted, our frame counter is truth.
            self.position_updated.emit(int(self._cur_frame * self._frame_dur_ms()))

    # ------------------------------------------------------------------ #
    # Zoom / pan
    # ------------------------------------------------------------------ #

    def _visible_region(self, zoom):
        """Size (in *video* pixels) of the region shown at the given zoom.

        Critical: the region's aspect ratio matches the VLC host window, NOT
        the video. When a crop is active VLC stretches the cropped region to
        fill its window ignoring aspect ratio; making crop_ar == host_ar means
        that stretch is the identity, so the picture is never distorted. The
        base (zoom == 1) region is the largest host-aspect rectangle that fits
        inside the video frame ("cover" fit).
        """
        vw, vh = self._get_video_size()
        if vw <= 0 or vh <= 0:
            return 0.0, 0.0
        hw = self._vlc_host.width() or 1
        hh = self._vlc_host.height() or 1
        target_ar = hw / hh
        if (vw / vh) >= target_ar:
            base_h = float(vh)
            base_w = vh * target_ar
        else:
            base_w = float(vw)
            base_h = vw / target_ar
        return base_w / zoom, base_h / zoom

    def _apply_crop(self):
        if self._zoom <= 1.0:
            self._player.video_set_crop_geometry(None)
            self.setCursor(Qt.ArrowCursor)
            log('crop: cleared (zoom<=1)')
            # Refresh paused frame after removing crop
            if not self._player.is_playing():
                QTimer.singleShot(30, self._player.next_frame)
            return

        vw, vh = self._get_video_size()
        if vw <= 0 or vh <= 0:
            log('crop: skipped, video size unknown (%dx%d)' % (vw, vh))
            return

        cw_f, ch_f = self._visible_region(self._zoom)
        cw = max(1, min(vw, int(round(cw_f))))
        ch = max(1, min(vh, int(round(ch_f))))
        cx = int(max(0.0, min(self._pan_x, vw - cw)))
        cy = int(max(0.0, min(self._pan_y, vh - ch)))
        self._pan_x = float(cx)
        self._pan_y = float(cy)

        crop_str = f'{cw}x{ch}+{cx}+{cy}'
        hw = self._vlc_host.width()
        hh = self._vlc_host.height()
        log('crop: set "%s" | zoom=%.3f video=%dx%d (ar=%.4f) crop_ar=%.4f host=%dx%d (ar=%.4f)'
            % (crop_str, self._zoom, vw, vh, vw / vh, cw / ch, hw, hh,
               (hw / hh) if hh else 0.0))
        self._player.video_set_crop_geometry(crop_str)

        # VLC only renders on the next frame — for paused video we must force one
        if not self._player.is_playing():
            QTimer.singleShot(30, self._player.next_frame)

        if self._drag_start is None:
            self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        log('wheel: delta=%d pos=(%d,%d) widget=%dx%d zoom=%.3f'
            % (delta, event.x(), event.y(), self.width(), self.height(), self._zoom))
        if delta == 0:
            return

        old_zoom = self._zoom
        if delta > 0:
            self._zoom = min(8.0, self._zoom * 1.25)
        else:
            self._zoom = max(1.0, self._zoom / 1.25)

        if self._zoom == old_zoom:
            return

        vw, vh = self._get_video_size()
        if vw <= 0 or vh <= 0:
            # Video size not known yet — just store zoom, apply on next cache update
            return

        w = self.width() or 1
        h = self.height() or 1

        # Keep the video pixel under the cursor stationary. The visible region
        # maps onto the full host window, so widget pixel -> video pixel uses
        # the host-aspect region size, not the raw video size.
        old_vis_w, old_vis_h = self._visible_region(old_zoom)
        cursor_vx = self._pan_x + event.x() * old_vis_w / w
        cursor_vy = self._pan_y + event.y() * old_vis_h / h

        new_vis_w, new_vis_h = self._visible_region(self._zoom)
        self._pan_x = cursor_vx - event.x() * new_vis_w / w
        self._pan_y = cursor_vy - event.y() * new_vis_h / h

        self._apply_crop()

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
            log('mouseMove(drag): pos=(%d,%d) d=(%d,%d) buttons=%s'
                % (event.x(), event.y(), dx, dy, event.buttons()))
            self._drag_start = event.pos()

            vw, vh = self._get_video_size()
            if vw <= 0 or vh <= 0:
                return

            w = self.width() or 1
            h = self.height() or 1
            vis_w, vis_h = self._visible_region(self._zoom)
            self._pan_x -= dx * vis_w / w
            self._pan_y -= dy * vis_h / h
            self._apply_crop()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        log('mouseRelease: button=%s pos=(%d,%d) was_dragging=%s'
            % (event.button(), event.x(), event.y(), self._drag_start is not None))
        if self._drag_start is not None:
            self._drag_start = None
            self.setCursor(Qt.OpenHandCursor if self._zoom > 1.0 else Qt.ArrowCursor)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()

