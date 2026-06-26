import re
import pytest
from player.debug_log import _Logger


@pytest.fixture
def log(tmp_path):
    """Fresh _Logger instance for each test (never the module-level singleton)."""
    return _Logger()


@pytest.fixture
def log_path(tmp_path):
    return str(tmp_path / 'test_debug.log')


def test_initially_disabled(log):
    assert log.is_enabled() is False


def test_log_when_disabled_creates_no_file(log, tmp_path):
    path = str(tmp_path / 'should_not_exist.log')
    log.log('hello')
    assert not (tmp_path / 'should_not_exist.log').exists()


def test_enable_creates_file(log, log_path):
    log.set_enabled(True, log_path)
    assert log.is_enabled() is True
    import os
    assert os.path.exists(log_path)


def test_log_writes_line_with_correct_format(log, log_path, tmp_path):
    log.set_enabled(True, log_path)
    log.log('hello')
    log.set_enabled(False)
    content = (tmp_path / 'test_debug.log').read_text(encoding='utf-8')
    assert re.search(r'\[\s*\d+\.\d+ ms\] hello', content)


def test_disable_stops_writes(log, log_path, tmp_path):
    log.set_enabled(True, log_path)
    log.set_enabled(False)
    assert log.is_enabled() is False
    size_after_disable = (tmp_path / 'test_debug.log').stat().st_size
    log.log('should not appear')
    assert (tmp_path / 'test_debug.log').stat().st_size == size_after_disable


def test_double_disable_is_safe(log, log_path):
    log.set_enabled(True, log_path)
    log.set_enabled(False)
    log.set_enabled(False)  # must not raise


def test_double_enable_does_not_reopen_file(log, log_path, tmp_path):
    log.set_enabled(True, log_path)
    fh_before = log._fh
    log.set_enabled(True, log_path)
    assert log._fh is fh_before  # same file handle, not reopened
    log.set_enabled(False)


def test_enable_with_bad_path_leaves_disabled(log):
    log.set_enabled(True, '/nonexistent_dir_xyz/log.txt')
    assert log.is_enabled() is False


def test_reenable_after_disable(log, tmp_path):
    p = str(tmp_path / 'reopen.log')
    log.set_enabled(True, p)
    log.log('first')
    log.set_enabled(False)
    log.set_enabled(True, p)
    log.log('second')
    log.set_enabled(False)
    content = (tmp_path / 'reopen.log').read_text(encoding='utf-8')
    assert 'first' in content
    assert 'second' in content
