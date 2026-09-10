"""Motion-detection helpers for the playlist utility — pure logic only.

No Qt, no mpv: the sensitivity → threshold curve, downscaling a raw ``bgr0``
screenshot buffer to packed grayscale, the mean absolute difference between two
grayscale frames, the sample-position builder (first and last frame are always
included) and the "has motion" decision. Unit-tested in
``tests/test_motion_detector.py``.

The mpv-driven background scanner that *uses* these helpers lives in
``player.motion_worker`` (kept separate so the test suite — which has no libmpv —
can import this module). Same split as ``media_scan`` vs ``thumbnail_worker``.
"""

from dataclasses import dataclass

# --------------------------------------------------------------------------- #
# Tunables
# --------------------------------------------------------------------------- #

DOWNSCALE_W = 64            # 16:9, ~2304 px — cheap enough for a pure-Python diff
DOWNSCALE_H = 36
MAX_SAMPLES_PER_FILE = 240  # hard cap on seek + screenshot round-trips per file
MIN_INTERVAL_S = 0.05       # floor for the resolved sampling interval
SEEK_LAND_TIMEOUT_S = 2.0   # wait for 'playback-restart' after a seek
META_TIMEOUT_S = 5.0        # wait for duration / fps after m.play()
FALLBACK_FPS = 25.0         # used when the container reports no fps
THRESH_MAX = 20.0           # MAD threshold at sensitivity == 1   (least sensitive)
THRESH_MIN = 0.4            # MAD threshold at sensitivity == 100 (most sensitive)
LAST_FRAME_EPS_S = 0.05     # back-off from the reported duration for the exact seek


# --------------------------------------------------------------------------- #
# Value objects
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class MotionConfig:
    sensitivity: int                       # 1..100
    sample_value: float                    # > 0
    sample_unit: str                       # 'seconds' | 'frames'
    downscale_w: int = DOWNSCALE_W
    downscale_h: int = DOWNSCALE_H
    max_samples: int = MAX_SAMPLES_PER_FILE
    fallback_fps: float = FALLBACK_FPS

    @property
    def threshold(self) -> float:
        return sensitivity_to_threshold(self.sensitivity)


@dataclass(frozen=True)
class MotionResult:
    has_motion: 'bool | None'              # None -> not enough frames to decide
    max_score: float
    pairs_compared: int


# --------------------------------------------------------------------------- #
# Pure logic
# --------------------------------------------------------------------------- #

def sensitivity_to_threshold(sensitivity: int) -> float:
    """Map a 1..100 sensitivity to a per-pixel MAD threshold.

    Higher sensitivity → lower threshold (smaller changes count as motion).
    Log interpolation between ``THRESH_MAX`` (s=1) and ``THRESH_MIN`` (s=100).
    Out-of-range values are clamped.
    """
    s = max(1, min(100, int(sensitivity)))
    return THRESH_MAX * (THRESH_MIN / THRESH_MAX) ** ((s - 1) / 99.0)


def rgb_luma(r: int, g: int, b: int) -> int:
    """ITU-R BT.601 luma, integer arithmetic."""
    return (r * 299 + g * 587 + b * 114) // 1000


def downsample_gray(data: bytes, w: int, h: int, stride: int,
                    out_w: int, out_h: int) -> bytes:
    """Nearest-neighbour downscale of an mpv ``bgr0`` screenshot to a tightly
    packed ``out_w * out_h`` grayscale byte string.

    Pixel byte order is B, G, R, 0 (little-endian ARGB32). Row ``n`` starts at
    ``n * stride``; ``stride`` may exceed ``w * 4`` — it is honoured.
    """
    out = bytearray(out_w * out_h)
    i = 0
    for oy in range(out_h):
        sy = min(h - 1, oy * h // out_h) if out_h else 0
        row = sy * stride
        for ox in range(out_w):
            sx = min(w - 1, ox * w // out_w) if out_w else 0
            base = row + sx * 4
            b = data[base]
            g = data[base + 1]
            r = data[base + 2]
            out[i] = (r * 299 + g * 587 + b * 114) // 1000
            i += 1
    return bytes(out)


def frame_diff_score(a: bytes, b: bytes) -> float:
    """Mean absolute difference of two equal-length grayscale buffers (0..255).

    A length mismatch or an empty buffer means "cannot compare" → ``0.0``.
    """
    if len(a) != len(b) or not a:
        return 0.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def frames_to_seconds(frames: float, fps: float) -> float:
    """Convert a frame count to seconds, using ``FALLBACK_FPS`` when fps <= 0."""
    if fps <= 0:
        fps = FALLBACK_FPS
    return frames / fps


def resolve_interval_seconds(unit: str, value: float, fps: float) -> float:
    """Resolve the configured sampling step to seconds, floored at
    ``MIN_INTERVAL_S``. An unknown unit is treated as ``'seconds'``.
    """
    if unit == 'frames':
        secs = frames_to_seconds(value, fps)
    else:
        secs = float(value)
    return max(MIN_INTERVAL_S, secs)


def build_sample_positions(duration_s: float, interval_s: float, *,
                           max_samples: int = MAX_SAMPLES_PER_FILE) -> list:
    """Sorted second-offsets to sample.

    * always starts at ``0.0``
    * steps by ``interval_s``
    * **always ends** with ``max(0.0, duration_s - LAST_FRAME_EPS_S)`` when the
      duration is known, even if that offset is not on a step boundary
    * de-dups offsets within ``1e-6`` so the final pair is never zero-length
    * if the result would exceed ``max_samples`` the first and last offsets are
      kept and the interior is evenly thinned
    * ``duration_s <= 0`` → ``[0.0]``
    """
    if duration_s <= 0:
        return [0.0]

    last_ts = max(0.0, duration_s - LAST_FRAME_EPS_S)
    positions = [0.0]
    step = max(interval_s, MIN_INTERVAL_S)
    t = step
    while t < last_ts:
        positions.append(t)
        t += step
    positions.append(last_ts)

    positions.sort()
    deduped = [positions[0]]
    for p in positions[1:]:
        if p - deduped[-1] > 1e-6:
            deduped.append(p)

    if len(deduped) > max_samples:
        first, last = deduped[0], deduped[-1]
        interior = deduped[1:-1]
        keep = max_samples - 2
        if keep <= 0:
            deduped = [first, last]
        else:
            thin = len(interior) / keep
            sampled = [interior[min(len(interior) - 1, int(k * thin))]
                       for k in range(keep)]
            deduped = [first] + sampled + [last]

    return deduped


def decide_motion(scores, threshold: float) -> bool:
    """``True`` as soon as any score exceeds ``threshold`` (lazy, early-exit)."""
    return any(s > threshold for s in scores)


def analyze_gray_frames(frames: list, threshold: float) -> MotionResult:
    """Walk consecutive grayscale frames, scoring each pair; stop at the first
    pair over ``threshold``. Fewer than two frames → an undecided result.
    """
    if len(frames) < 2:
        return MotionResult(None, 0.0, 0)
    max_score = 0.0
    pairs = 0
    for a, b in zip(frames, frames[1:]):
        score = frame_diff_score(a, b)
        pairs += 1
        if score > max_score:
            max_score = score
        if score > threshold:
            return MotionResult(True, max_score, pairs)
    return MotionResult(False, max_score, pairs)
