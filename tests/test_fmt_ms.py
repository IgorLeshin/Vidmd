import pytest
from player.control_bar import _fmt_ms


@pytest.mark.parametrize('ms, expected', [
    (0,          '00:00'),
    (1_000,      '00:01'),
    (59_000,     '00:59'),
    (60_000,     '01:00'),
    (3_599_000,  '59:59'),
    (3_600_000,  '1:00:00'),   # hours are NOT zero-padded
    (3_661_000,  '1:01:01'),
    (36_000_000, '10:00:00'),
])
def test_fmt_ms(ms, expected):
    assert _fmt_ms(ms) == expected


def test_fmt_ms_negative():
    assert _fmt_ms(-1) == '--:--'
    assert _fmt_ms(-999) == '--:--'
