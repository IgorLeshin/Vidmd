import random

import pytest

from player.playlist_model import PlaylistModel, RepeatMode


def _model(n=3):
    m = PlaylistModel(rng=random.Random(0))
    m.add_paths([f'/v/{i}.mp4' for i in range(n)])
    return m


# --- add_paths / dedup ------------------------------------------------- #

def test_add_paths_returns_count_and_appends():
    m = PlaylistModel()
    assert m.add_paths(['/a.mp4', '/b.mp4']) == 2
    assert len(m) == 2


def test_add_paths_skips_duplicates_across_calls_and_within_batch():
    m = PlaylistModel()
    m.add_paths(['/a.mp4'])
    added = m.add_paths(['/a.mp4', '/b.mp4', '/b.mp4'])
    assert added == 1
    assert [e.path for e in m.entries()] == ['/a.mp4', '/b.mp4']


# --- next_index: RepeatMode ------------------------------------------- #

def test_next_from_none_returns_first():
    m = _model()
    assert m.next_index() == 0


def test_next_sequential_off_stops_after_last():
    m = _model()
    m.set_current(2)
    assert m.next_index() is None


def test_next_repeat_all_wraps():
    m = _model()
    m.set_current(2)
    m.set_repeat(RepeatMode.ALL)
    assert m.next_index() == 0


def test_next_repeat_one_returns_current():
    m = _model()
    m.set_current(1)
    m.set_repeat(RepeatMode.ONE)
    assert m.next_index() == 1


def test_prev_off_stops_before_first():
    m = _model()
    m.set_current(0)
    assert m.prev_index() is None


def test_prev_repeat_all_wraps_to_last():
    m = _model()
    m.set_current(0)
    m.set_repeat(RepeatMode.ALL)
    assert m.prev_index() == 2


# --- shuffle --------------------------------------------------------- #

def test_shuffle_visits_every_item_once_per_lap():
    m = _model(5)
    m.set_shuffle(True)
    seq = m._sequence()
    visited = [seq[0]]
    m.set_current(seq[0])
    for _ in range(4):
        nxt = m.next_index()
        assert nxt is not None
        visited.append(nxt)
        m.set_current(nxt)
    assert sorted(visited) == [0, 1, 2, 3, 4]


def test_shuffle_off_stops_at_lap_end():
    m = _model(3)
    m.set_shuffle(True)
    seq = m._sequence()
    m.set_current(seq[-1])
    assert m.next_index() is None


# --- remove / move reindex current --------------------------------- #

def test_remove_keeps_current_pointing_at_same_entry():
    m = _model(4)
    m.set_current(2)
    m.remove([0])
    assert m.current_entry().path == '/v/2.mp4'
    assert m.current_index() == 1


def test_remove_current_entry_clears_current():
    m = _model(4)
    m.set_current(1)
    m.remove([1])
    assert m.current_index() is None


def test_move_tracks_current_entry():
    m = _model(4)
    m.set_current(0)
    m.move(0, 3)
    assert m.current_entry().path == '/v/0.mp4'
    assert m.current_index() == 3


def test_reorder_applies_new_path_order_and_keeps_current():
    m = _model(3)
    m.set_current(1)
    m.reorder(['/v/2.mp4', '/v/0.mp4', '/v/1.mp4'])
    assert [e.path for e in m.entries()] == ['/v/2.mp4', '/v/0.mp4', '/v/1.mp4']
    assert m.current_entry().path == '/v/1.mp4'
    assert m.current_index() == 2


def test_reorder_ignores_mismatched_list():
    m = _model(3)
    m.reorder(['/v/2.mp4', '/v/0.mp4'])          # wrong length -> no change
    assert [e.path for e in m.entries()] == ['/v/0.mp4', '/v/1.mp4', '/v/2.mp4']


def test_mark_missing_flags_entry():
    m = _model(2)
    m.mark_missing(1, True)
    assert m.entries()[1].missing is True
    m.mark_missing(1, False)
    assert m.entries()[1].missing is False


# --- motion tri-state -------------------------------------------- #

def test_entry_motion_defaults_none():
    from player.playlist_model import PlaylistEntry
    assert PlaylistEntry('/x.mp4').motion is None
    assert _model(1).entries()[0].motion is None


@pytest.mark.parametrize('value', [True, False, None])
def test_mark_motion_sets_tristate(value):
    m = _model(2)
    m.mark_motion(1, value)
    assert m.entries()[1].motion is value


def test_mark_motion_out_of_range_is_noop():
    m = _model(2)
    m.mark_motion(-1, True)
    m.mark_motion(9, True)
    assert [e.motion for e in m.entries()] == [None, None]


def test_clear_motion_resets_all():
    m = _model(3)
    m.mark_motion(0, True)
    m.mark_motion(2, False)
    m.clear_motion()
    assert [e.motion for e in m.entries()] == [None, None, None]


def test_reorder_preserves_motion_flag():
    m = _model(3)
    m.mark_motion(0, False)
    m.reorder(['/v/2.mp4', '/v/1.mp4', '/v/0.mp4'])
    assert m.entries()[2].path == '/v/0.mp4'
    assert m.entries()[2].motion is False


def test_remove_preserves_motion_on_survivors():
    m = _model(3)
    m.mark_motion(2, True)
    m.remove([0])
    assert m.entries()[-1].path == '/v/2.mp4'
    assert m.entries()[-1].motion is True


# --- motion_ms (detected motion start position) --------------------- #

def test_entry_motion_ms_defaults_none():
    from player.playlist_model import PlaylistEntry
    assert PlaylistEntry('/x.mp4').motion_ms is None
    assert _model(1).entries()[0].motion_ms is None


def test_mark_motion_sets_motion_ms():
    m = _model(2)
    m.mark_motion(1, True, 4200)
    assert m.entries()[1].motion is True
    assert m.entries()[1].motion_ms == 4200


def test_mark_motion_defaults_motion_ms_to_none():
    m = _model(2)
    m.mark_motion(1, False)
    assert m.entries()[1].motion_ms is None


def test_clear_motion_resets_motion_ms():
    m = _model(2)
    m.mark_motion(0, True, 1000)
    m.clear_motion()
    assert m.entries()[0].motion_ms is None


def test_reorder_preserves_motion_ms():
    m = _model(3)
    m.mark_motion(0, True, 500)
    m.reorder(['/v/2.mp4', '/v/1.mp4', '/v/0.mp4'])
    assert m.entries()[2].path == '/v/0.mp4'
    assert m.entries()[2].motion_ms == 500


def test_remove_preserves_motion_ms_on_survivors():
    m = _model(3)
    m.mark_motion(2, True, 750)
    m.remove([0])
    assert m.entries()[-1].path == '/v/2.mp4'
    assert m.entries()[-1].motion_ms == 750


def test_current_motion_ms_reads_current_entry():
    m = _model(2)
    m.mark_motion(1, True, 999)
    m.set_current(1)
    assert m.current_motion_ms() == 999


def test_current_motion_ms_none_when_no_current():
    m = _model(2)
    assert m.current_motion_ms() is None


# --- empty list ---------------------------------------------------- #

def test_navigation_on_empty_list_returns_none():
    m = PlaylistModel()
    assert m.next_index() is None
    assert m.prev_index() is None
    assert m.current_entry() is None


def test_clear_resets_everything():
    m = _model()
    m.set_current(1)
    m.clear()
    assert len(m) == 0
    assert m.current_index() is None
