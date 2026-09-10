"""Pure-logic tests for player.motion_detector (no Qt, no mpv)."""

import pytest

from player.motion_detector import (
    DOWNSCALE_H,
    DOWNSCALE_W,
    FALLBACK_FPS,
    LAST_FRAME_EPS_S,
    MIN_INTERVAL_S,
    THRESH_MAX,
    THRESH_MIN,
    MotionConfig,
    MotionResult,
    analyze_gray_frames,
    build_sample_positions,
    decide_motion,
    downsample_gray,
    frame_diff_score,
    frames_to_seconds,
    resolve_interval_seconds,
    rgb_luma,
    sensitivity_to_threshold,
)


# --- sensitivity_to_threshold ------------------------------------------- #

def test_threshold_endpoints():
    assert sensitivity_to_threshold(1) == pytest.approx(THRESH_MAX)
    assert sensitivity_to_threshold(100) == pytest.approx(THRESH_MIN)


def test_threshold_monotonic_non_increasing():
    vals = [sensitivity_to_threshold(s) for s in range(1, 101)]
    assert all(a >= b for a, b in zip(vals, vals[1:]))


def test_threshold_midpoint_between_noise_and_motion():
    assert 1.5 < sensitivity_to_threshold(50) < 5.0


@pytest.mark.parametrize('bad, same_as', [(0, 1), (-10, 1), (150, 100), (999, 100)])
def test_threshold_clamps_out_of_range(bad, same_as):
    expected = sensitivity_to_threshold(same_as)
    assert sensitivity_to_threshold(bad) == pytest.approx(expected)


# --- rgb_luma ---------------------------------------------------------- #

@pytest.mark.parametrize('rgb, luma', [
    ((255, 255, 255), 255),
    ((0, 0, 0), 0),
    ((255, 0, 0), 76),
    ((0, 255, 0), 149),
    ((0, 0, 255), 29),
])
def test_rgb_luma(rgb, luma):
    assert rgb_luma(*rgb) == luma


# --- downsample_gray ------------------------------------------------- #

def test_downsample_solid_grey_tight_stride():
    w = h = 4
    stride = w * 4
    data = bytes([128, 128, 128, 0] * (w * h))
    out = downsample_gray(data, w, h, stride, 2, 2)
    assert out == bytes([128, 128, 128, 128])


def test_downsample_ignores_row_padding():
    w = h = 2
    stride = w * 4 + 4  # 4 padding bytes per row
    row = bytes([128, 128, 128, 0] * w) + b'\xff\xff\xff\xff'
    data = row * h
    out = downsample_gray(data, w, h, stride, 2, 2)
    assert out == bytes([128, 128, 128, 128])


def test_downsample_output_length_for_non_divisible_size():
    w, h = 7, 5
    stride = w * 4
    data = bytes([10, 20, 30, 0] * (w * h))
    out = downsample_gray(data, w, h, stride, DOWNSCALE_W, DOWNSCALE_H)
    assert len(out) == DOWNSCALE_W * DOWNSCALE_H


def test_downsample_nearest_neighbour_picks_expected_pixels():
    # 2x2 source: red, green / blue, white   (bytes are B, G, R, 0)
    w = h = 2
    stride = w * 4
    data = bytes([
        0, 0, 255, 0,   0, 255, 0, 0,      # red, green
        255, 0, 0, 0,   255, 255, 255, 0,  # blue, white
    ])
    out = downsample_gray(data, w, h, stride, 2, 2)
    assert out == bytes([76, 149, 29, 255])


# --- frame_diff_score ---------------------------------------------- #

def test_diff_identical_is_zero():
    buf = bytes(range(256))
    assert frame_diff_score(buf, buf) == 0.0


def test_diff_black_vs_white_is_max():
    n = 100
    assert frame_diff_score(b'\x00' * n, b'\xff' * n) == 255.0


def test_diff_half_pixels_changed_by_ten():
    n = 100
    a = bytes([50] * n)
    b = bytes([60] * (n // 2) + [50] * (n // 2))
    assert frame_diff_score(a, b) == pytest.approx(5.0)


def test_diff_length_mismatch_is_zero():
    assert frame_diff_score(b'\x01\x02\x03', b'\x01\x02') == 0.0


def test_diff_empty_is_zero():
    assert frame_diff_score(b'', b'') == 0.0


# --- frames_to_seconds ------------------------------------------- #

@pytest.mark.parametrize('frames, fps, expected', [
    (50, 25, 2.0),
    (30, 0, 30 / FALLBACK_FPS),
    (30, -5, 30 / FALLBACK_FPS),
])
def test_frames_to_seconds(frames, fps, expected):
    assert frames_to_seconds(frames, fps) == pytest.approx(expected)


# --- resolve_interval_seconds ---------------------------------- #

@pytest.mark.parametrize('unit, value, fps, expected', [
    ('seconds', 3.0, 999, 3.0),
    ('frames', 30, 30.0, 1.0),
    ('frames', 1, 30.0, MIN_INTERVAL_S),          # 1/30 < floor
    ('seconds', 0.001, 0, MIN_INTERVAL_S),
    ('bogus', 2.0, 25, 2.0),                      # unknown unit == seconds
])
def test_resolve_interval_seconds(unit, value, fps, expected):
    assert resolve_interval_seconds(unit, value, fps) == pytest.approx(expected)


# --- build_sample_positions ---------------------------------- #

def test_positions_start_zero_end_last_frame():
    pos = build_sample_positions(10.0, 2.0)
    assert pos[0] == 0.0
    assert pos[-1] == pytest.approx(10.0 - LAST_FRAME_EPS_S)
    assert all(a < b for a, b in zip(pos, pos[1:]))


def test_positions_appends_last_frame_off_boundary():
    pos = build_sample_positions(10.0, 3.0)
    assert pos[:4] == [0.0, 3.0, 6.0, 9.0]
    assert pos[-1] == pytest.approx(9.95)
    assert len(pos) == 5


def test_positions_interval_larger_than_duration_keeps_first_and_last():
    pos = build_sample_positions(10.0, 100.0)
    assert len(pos) == 2
    assert pos[0] == 0.0
    assert pos[-1] == pytest.approx(9.95)


def test_positions_zero_duration():
    assert build_sample_positions(0.0, 2.0) == [0.0]
    assert build_sample_positions(-3.0, 2.0) == [0.0]


def test_positions_no_duplicate_when_step_lands_on_last():
    pos = build_sample_positions(10.05, 5.0)   # last_ts == 10.0, step lands on it
    assert len(set(pos)) == len(pos)


def test_positions_respects_max_samples():
    pos = build_sample_positions(1000.0, 1.0, max_samples=10)
    assert len(pos) == 10
    assert pos[0] == 0.0
    assert pos[-1] == pytest.approx(1000.0 - LAST_FRAME_EPS_S)
    assert all(a < b for a, b in zip(pos, pos[1:]))


# --- decide_motion / analyze_gray_frames ------------------- #

def test_decide_motion_all_below():
    assert decide_motion([0.1, 0.2, 0.3], 1.0) is False


def test_decide_motion_one_above():
    assert decide_motion([0.1, 5.0, 0.2], 1.0) is True


def test_decide_motion_is_lazy():
    def scores():
        yield 0.1
        yield 9.0            # triggers -> any() must stop here
        raise AssertionError('consumed past the trigger')

    assert decide_motion(scores(), 1.0) is True


def test_analyze_all_static():
    frames = [b'\x10' * 16, b'\x11' * 16, b'\x10' * 16]
    res = analyze_gray_frames(frames, threshold=5.0)
    assert res.has_motion is False
    assert res.pairs_compared == 2


def test_analyze_detects_motion_and_early_exits():
    frames = [b'\x00' * 16, b'\xff' * 16, b'\x00' * 16]
    res = analyze_gray_frames(frames, threshold=5.0)
    assert res.has_motion is True
    assert res.pairs_compared == 1
    assert res.max_score == pytest.approx(255.0)


@pytest.mark.parametrize('frames', [[], [b'\x00' * 16]])
def test_analyze_too_few_frames_is_undecided(frames):
    assert analyze_gray_frames(frames, threshold=1.0) == MotionResult(None, 0.0, 0)


# --- MotionConfig ------------------------------------------ #

def test_motion_config_positional_and_defaults():
    cfg = MotionConfig(50, 1.0, 'seconds')
    assert cfg.downscale_w == DOWNSCALE_W
    assert cfg.downscale_h == DOWNSCALE_H
    assert cfg.threshold == pytest.approx(sensitivity_to_threshold(50))


def test_motion_config_is_frozen():
    cfg = MotionConfig(10, 2.0, 'frames')
    with pytest.raises(Exception):
        cfg.sensitivity = 99
