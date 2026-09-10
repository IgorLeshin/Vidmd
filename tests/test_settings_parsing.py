import pytest
from unittest.mock import patch, MagicMock

from player.settings import (
    AppSettings,
    _speed_label,
    _DEFAULT_SPEEDS,
    DEFAULT_FRAME_INTERVALS,
    DEFAULT_MOTION_SENSITIVITY,
    DEFAULT_MOTION_SAMPLE_VALUE,
    DEFAULT_MOTION_SAMPLE_UNIT,
)


@pytest.fixture
def mock_qs():
    """Patch QSettings so AppSettings never touches the Windows registry."""
    with patch('player.settings.QSettings') as MockQS:
        instance = MagicMock()
        MockQS.return_value = instance
        yield instance


# ---------------------------------------------------------------------------
# _speed_label
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('val, label', [
    (1.0,  '1x'),
    (0.25, '0.25x'),
    (1.5,  '1.5x'),
    (2.0,  '2x'),
])
def test_speed_label(val, label):
    assert _speed_label(val) == label


# ---------------------------------------------------------------------------
# AppSettings.speeds()
# ---------------------------------------------------------------------------

def test_speeds_valid_json(mock_qs):
    mock_qs.value.return_value = '[["0.5x", 0.5], ["1x", 1.0]]'
    s = AppSettings()
    assert s.speeds() == [('0.5x', 0.5), ('1x', 1.0)]


def test_speeds_none_returns_defaults(mock_qs):
    mock_qs.value.return_value = None
    s = AppSettings()
    assert s.speeds() == list(_DEFAULT_SPEEDS)


def test_speeds_invalid_json_returns_defaults(mock_qs):
    mock_qs.value.return_value = 'not valid json{'
    s = AppSettings()
    assert s.speeds() == list(_DEFAULT_SPEEDS)


def test_speeds_non_list_json_returns_defaults(mock_qs):
    # JSON string → iterating gives chars → float() fails → fallback
    mock_qs.value.return_value = '"just a string"'
    s = AppSettings()
    assert s.speeds() == list(_DEFAULT_SPEEDS)


# ---------------------------------------------------------------------------
# AppSettings.frame_intervals()
# ---------------------------------------------------------------------------

def test_frame_intervals_valid_json(mock_qs):
    mock_qs.value.return_value = '[["2 fps", 500.0], ["10 fps", 100.0]]'
    s = AppSettings()
    assert s.frame_intervals() == [('2 fps', 500.0), ('10 fps', 100.0)]


def test_frame_intervals_none_returns_defaults(mock_qs):
    mock_qs.value.return_value = None
    s = AppSettings()
    assert s.frame_intervals() == list(DEFAULT_FRAME_INTERVALS)


def test_frame_intervals_invalid_json_returns_defaults(mock_qs):
    mock_qs.value.return_value = ']]broken[['
    s = AppSettings()
    assert s.frame_intervals() == list(DEFAULT_FRAME_INTERVALS)


# ---------------------------------------------------------------------------
# AppSettings.thumbnail_size()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('raw, expected', [
    ('160x90',  (160, 90)),
    ('240x135', (240, 135)),
    ('320x180', (320, 180)),
])
def test_thumbnail_size_valid(mock_qs, raw, expected):
    mock_qs.value.return_value = raw
    s = AppSettings()
    assert s.thumbnail_size() == expected


@pytest.mark.parametrize('raw', ['', '999x999', 'bad', '0x0'])
def test_thumbnail_size_invalid_returns_default(mock_qs, raw):
    mock_qs.value.return_value = raw
    s = AppSettings()
    assert s.thumbnail_size() == (240, 135)


# ---------------------------------------------------------------------------
# AppSettings — playlist dock chrome (repeat / shuffle / window_state)
# ---------------------------------------------------------------------------

def test_playlist_repeat_default_and_roundtrip(mock_qs):
    mock_qs.value.return_value = 0
    s = AppSettings()
    assert s.playlist_repeat() == 0
    s.set_playlist_repeat(2)
    mock_qs.setValue.assert_called_with('playlist_repeat', 2)


def test_playlist_shuffle_roundtrip(mock_qs):
    mock_qs.value.return_value = True
    s = AppSettings()
    assert s.playlist_shuffle() is True
    s.set_playlist_shuffle(False)
    mock_qs.setValue.assert_called_with('playlist_shuffle', False)


def test_window_state_returns_none_when_unset(mock_qs):
    mock_qs.value.return_value = None
    assert AppSettings().window_state() is None


def test_window_state_passes_value_through(mock_qs):
    sentinel = b'\x01\x02opaque'
    mock_qs.value.return_value = sentinel
    assert AppSettings().window_state() == sentinel


def test_window_geometry_roundtrip(mock_qs):
    mock_qs.value.return_value = None
    assert AppSettings().window_geometry() is None
    geo = b'\x99geometry-blob'
    AppSettings().set_window_geometry(geo)
    mock_qs.setValue.assert_called_with('window_geometry', geo)


# ---------------------------------------------------------------------------
# AppSettings — motion-detection utility
# ---------------------------------------------------------------------------

def test_motion_defaults_literals():
    assert DEFAULT_MOTION_SENSITIVITY == 50
    assert DEFAULT_MOTION_SAMPLE_VALUE == 1.0
    assert DEFAULT_MOTION_SAMPLE_UNIT == 'seconds'


@pytest.mark.parametrize('raw, expected', [
    (None, 50), (73, 73), (1, 1), (100, 100),
    (0, 50), (150, 50), ('abc', 50),
])
def test_motion_sensitivity(mock_qs, raw, expected):
    mock_qs.value.return_value = raw
    assert AppSettings().motion_sensitivity() == expected


def test_motion_sensitivity_roundtrip(mock_qs):
    mock_qs.value.return_value = 50
    AppSettings().set_motion_sensitivity(60)
    mock_qs.setValue.assert_called_with('motion_sensitivity', 60)


@pytest.mark.parametrize('raw, expected', [
    (None, 1.0), (2.5, 2.5), (0, 1.0), (-3, 1.0), ('x', 1.0),
])
def test_motion_sample_value(mock_qs, raw, expected):
    mock_qs.value.return_value = raw
    assert AppSettings().motion_sample_value() == expected


def test_motion_sample_value_roundtrip(mock_qs):
    mock_qs.value.return_value = 1.0
    AppSettings().set_motion_sample_value(2.0)
    mock_qs.setValue.assert_called_with('motion_sample_value', 2.0)


@pytest.mark.parametrize('raw, expected', [
    ('seconds', 'seconds'), ('frames', 'frames'),
    ('garbage', 'seconds'), ('', 'seconds'),
])
def test_motion_sample_unit(mock_qs, raw, expected):
    mock_qs.value.return_value = raw
    assert AppSettings().motion_sample_unit() == expected


def test_motion_sample_unit_roundtrip(mock_qs):
    mock_qs.value.return_value = 'seconds'
    AppSettings().set_motion_sample_unit('frames')
    mock_qs.setValue.assert_called_with('motion_sample_unit', 'frames')


def test_motion_sample_unit_rejects_junk_on_write(mock_qs):
    mock_qs.value.return_value = 'seconds'
    AppSettings().set_motion_sample_unit('junk')
    mock_qs.setValue.assert_called_with('motion_sample_unit', 'seconds')
