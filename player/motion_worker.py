"""Background motion scanner — a hidden mpv instance driven on a ``QThread``.

Mirrors ``player.thumbnail_worker.ThumbnailWorker``: the worker is moved to its
own thread, every entry point is a queued slot, and the mpv event / property
callbacks fire on mpv-internal threads where they only ``Event.set()`` — never
touch Qt. ``cancel()`` just sets a ``threading.Event`` and is safe to call
straight from the GUI thread.

The frame math lives in ``player.motion_detector`` (pure, unit-tested); this
module only handles decoding and seeking.
"""

import threading

import mpv
from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from player import debug_log
from player import vmde_stream
from player.motion_detector import (
    META_TIMEOUT_S,
    SEEK_LAND_TIMEOUT_S,
    MotionConfig,
    build_sample_positions,
    downsample_gray,
    frame_diff_score,
    resolve_interval_seconds,
)


class MotionScanWorker(QObject):
    file_analyzed = pyqtSignal(str, object, object)  # (path, True|False|None, motion_ts_s)
    progress = pyqtSignal(int, int)           # (done_count, total)
    finished = pyqtSignal()
    error = pyqtSignal(str, str)              # (path, message)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mpv = None
        self._seek_done = threading.Event()
        self._meta_evt = threading.Event()
        self._cancel = threading.Event()
        self._skip_lock = threading.Lock()
        self._skip = set()
        self._duration_s = 0.0
        self._fps = 0.0

    # ------------------------------------------------------------------ #
    # Slots
    # ------------------------------------------------------------------ #

    def cancel(self) -> None:
        """Stop the current run as soon as possible (cross-thread safe)."""
        self._cancel.set()

    def skip(self, path: str) -> None:
        """Drop ``path`` from the run in progress (cross-thread safe) — used
        when a file is removed from the playlist while it's still queued or
        being analyzed, so removing it actually stops the scan from touching
        it instead of silently finishing the work for a file that's gone.
        """
        with self._skip_lock:
            self._skip.add(path)

    def _is_skipped(self, path: str) -> bool:
        with self._skip_lock:
            return path in self._skip

    @pyqtSlot(list, object)
    def analyze(self, paths: list, config: MotionConfig) -> None:
        self._cancel.clear()
        with self._skip_lock:
            self._skip.clear()
        total = len(paths)
        try:
            for i, path in enumerate(paths):
                if self._cancel.is_set():
                    break
                if self._is_skipped(path):
                    self.progress.emit(i + 1, total)
                    continue
                result, motion_ts = None, None
                try:
                    result, motion_ts = self._analyze_one(path, config)
                except Exception as e:                       # never abort the run
                    debug_log.log('MotionScanWorker: %s: %r' % (path, e))
                    self.error.emit(path, repr(e))
                finally:
                    self._close_mpv()
                self.file_analyzed.emit(path, result, motion_ts)
                self.progress.emit(i + 1, total)
        finally:
            self.finished.emit()

    # ------------------------------------------------------------------ #
    # Per-file analysis
    # ------------------------------------------------------------------ #

    def _analyze_one(self, path: str, cfg: MotionConfig):
        """Returns ``(True|False|None, motion_ts_seconds|None)``.

        ``motion_ts_seconds`` is the last known-static sample before the
        exceedance that triggered a ``True`` result — a good "start of motion"
        seek target — and is ``None`` for every other outcome.
        """
        self._duration_s = 0.0
        self._fps = 0.0
        self._open_mpv(path)
        if self._mpv is None:
            return None, None

        duration_s, fps = self._wait_meta()
        interval_s = resolve_interval_seconds(
            cfg.sample_unit, cfg.sample_value, fps or cfg.fallback_fps)
        positions = build_sample_positions(
            duration_s, interval_s, max_samples=cfg.max_samples)
        threshold = cfg.threshold
        last_idx = len(positions) - 1
        # "Did the seek actually move?" guard — half a step, clamped to [0.15, 1.0].
        min_move = max(0.15, min(interval_s * 0.5, 1.0))

        prev_gray = None
        prev_landed = None
        pairs = 0
        for idx, ts in enumerate(positions):
            if self._cancel.is_set() or self._is_skipped(path):
                return None, None

            if idx == 0:
                gray, landed = self._grab_at(ts, cfg, 'none')
                if gray is None:                      # nothing decoded yet
                    gray, landed = self._grab_at(0.0, cfg, 'keyframes')
            elif idx == last_idx:
                gray, landed = self._grab_at(ts, cfg, 'exact')
                if gray is None:
                    gray, landed = self._grab_at(
                        max(0.0, duration_s - 1.0), cfg, 'keyframes')
            else:
                gray, landed = self._grab_at(ts, cfg, 'keyframes')
                if (gray is not None and prev_landed is not None
                        and landed - prev_landed < min_move):
                    # A sparse-keyframe file: the fast seek landed back on the
                    # previous frame. Pay for one exact seek so the sample moves.
                    g2, l2 = self._grab_at(ts, cfg, 'exact')
                    if g2 is not None:
                        gray, landed = g2, l2

            if gray is None:
                continue
            if prev_gray is not None:
                pairs += 1
                if frame_diff_score(prev_gray, gray) > threshold:
                    # early-exit: motion — anchor on the last static sample so
                    # playback starts a touch before the motion, not after it.
                    start_ts = prev_landed if prev_landed is not None else landed
                    return True, start_ts
            prev_gray, prev_landed = gray, landed
        return (None, None) if pairs == 0 else (False, None)

    def _grab_at(self, seconds: float, cfg: MotionConfig, mode: str):
        """Seek (``mode='none'`` skips the seek) and grab a downscaled grayscale
        frame. Returns ``(gray_bytes | None, landed_seconds)``.
        """
        try:
            if mode != 'none':
                self._seek(seconds, mode)
            gray = self._screenshot_gray(cfg)
            return gray, self._safe_time_pos(seconds)
        except Exception as e:
            debug_log.log(
                'MotionScanWorker._grab_at(%.3f, %s): %r' % (seconds, mode, e))
            return None, float(seconds)

    def _safe_time_pos(self, fallback: float) -> float:
        try:
            v = self._mpv.time_pos
            return float(v) if v is not None else float(fallback)
        except Exception:
            return float(fallback)

    def _screenshot_gray(self, cfg: MotionConfig):
        res = self._mpv.command('screenshot-raw', 'video')
        if isinstance(res, dict) and 'data' in res:
            return downsample_gray(bytes(res['data']), res['w'], res['h'],
                                   res['stride'], cfg.downscale_w, cfg.downscale_h)
        return None

    def _seek(self, seconds: float, mode: str) -> bool:
        self._seek_done.clear()
        self._mpv.command('seek', seconds, 'absolute', mode)
        return self._seek_done.wait(timeout=SEEK_LAND_TIMEOUT_S)

    def _wait_meta(self) -> tuple:
        self._meta_evt.wait(timeout=META_TIMEOUT_S)
        self._seek_done.wait(timeout=SEEK_LAND_TIMEOUT_S)     # first frame decoded
        fps = self._fps
        if fps <= 0:
            try:
                fps = float(self._mpv.estimated_vf_fps or 0.0)
            except Exception:
                fps = 0.0
        return self._duration_s, fps

    # ------------------------------------------------------------------ #
    # mpv lifecycle
    # ------------------------------------------------------------------ #

    def _open_mpv(self, path: str) -> None:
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

            @m.property_observer('duration')
            def _on_duration(_name, value):
                if value:
                    self._duration_s = float(value)
                    self._meta_evt.set()

            @m.property_observer('container-fps')
            def _on_fps(_name, value):
                if value:
                    self._fps = float(value)

            self._seek_done.clear()
            self._meta_evt.clear()
            m.play(vmde_stream.mpv_path(path))
        except Exception as e:
            debug_log.log('MotionScanWorker._open_mpv: %r' % e)
            self._mpv = None

    def _close_mpv(self) -> None:
        if self._mpv is not None:
            try:
                self._mpv.terminate()
            except Exception:
                pass
            self._mpv = None
