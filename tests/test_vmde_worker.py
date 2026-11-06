"""VmdeWorker.run driven synchronously (direct signal connections, no thread,
no QApplication) + the playlist-model / settings bits the feature relies on."""

import os
from unittest.mock import MagicMock, patch

import pytest

from player import vmde
from player import vmde_worker as vw
from player.playlist_model import PlaylistModel
from player.settings import AppSettings

ITER = 1000


@pytest.fixture
def ring():
    r = vmde.KeyRing()
    r.add_pin('1234')
    return r


def _job(pin='1234', salt=b'c' * 16):
    return vw.CryptoJob(pin, salt, vmde.derive_key(pin, salt, ITER), ITER)


def _run(worker, mode, paths, job):
    done, progress, finished = [], [], []
    worker.file_done.connect(lambda *a: done.append(a))
    worker.progress.connect(lambda *a: progress.append(a))
    worker.finished.connect(lambda: finished.append(True))
    worker.run(mode, paths, job)
    assert finished == [True]
    return done, progress


@pytest.fixture
def videos(tmp_path):
    a = tmp_path / 'a.mp4'
    b = tmp_path / 'b.mkv'
    a.write_bytes(os.urandom(300_000))
    b.write_bytes(os.urandom(70_000))
    return a, b


def test_encrypt_then_decrypt_roundtrip(videos, ring):
    a, b = videos
    w = vw.VmdeWorker(ring)
    done, progress = _run(w, vw.MODE_ENCRYPT, [str(a), str(b)], _job())
    assert [d[2] for d in done] == [vw.OK, vw.OK]
    enc = [d[1] for d in done]
    assert enc == [str(a.with_suffix('.vmde')), str(b.with_suffix('.vmde'))]
    assert all(vmde.is_vmde(p) for p in enc)
    assert progress[-1][2] == progress[-1][3]                  # 100 % at the end
    assert a.exists() and b.exists()                            # originals kept

    done, _ = _run(vw.VmdeWorker(ring), vw.MODE_DECRYPT, enc, vw.CryptoJob())
    assert [d[2] for d in done] == [vw.OK, vw.OK]
    out = [d[1] for d in done]
    assert out == [str(a.with_name('a (1).mp4')), str(b.with_name('b (1).mkv'))]
    assert open(out[0], 'rb').read() == a.read_bytes()
    assert open(out[1], 'rb').read() == b.read_bytes()


def test_skips_wrong_kind(videos, ring):
    a, _ = videos
    _run(vw.VmdeWorker(ring), vw.MODE_ENCRYPT, [str(a)], _job())
    enc = str(a.with_suffix('.vmde'))
    done, _ = _run(vw.VmdeWorker(ring), vw.MODE_ENCRYPT, [enc], _job())
    assert done[0][2] == vw.SKIPPED
    done, _ = _run(vw.VmdeWorker(ring), vw.MODE_DECRYPT, [str(a)], vw.CryptoJob())
    assert done[0][2] == vw.SKIPPED


def test_decrypt_with_unknown_pin_is_locked(videos, ring):
    a, _ = videos
    _run(vw.VmdeWorker(ring), vw.MODE_ENCRYPT, [str(a)], _job())
    other = vmde.KeyRing()
    other.add_pin('9999')
    done, _ = _run(vw.VmdeWorker(other), vw.MODE_DECRYPT,
                   [str(a.with_suffix('.vmde'))], vw.CryptoJob())
    assert done[0][2] == vw.LOCKED
    assert not os.path.exists(a.with_name('a (1).mp4'))


def test_cancel_marks_remaining_and_leaves_no_partial(videos, ring):
    a, b = videos
    w = vw.VmdeWorker(ring)
    w.progress.connect(lambda *a_: w.cancel())                 # cancel at the first tick
    done, _ = _run(w, vw.MODE_ENCRYPT, [str(a), str(b)], _job())
    assert [d[2] for d in done] == [vw.CANCELLED, vw.CANCELLED]
    assert not os.path.exists(a.with_suffix('.vmde'))
    assert not os.path.exists(b.with_suffix('.vmde'))


def test_failed_file_does_not_abort_run(videos, ring, tmp_path):
    a, _ = videos
    done, _ = _run(vw.VmdeWorker(ring), vw.MODE_ENCRYPT,
                   [str(tmp_path / 'gone.mp4'), str(a)], _job())
    assert [d[2] for d in done] == [vw.FAILED, vw.OK]


# --- PlaylistModel.insert_after / protected -------------------------------- #

def test_insert_after_places_right_after_anchor_and_keeps_current():
    m = PlaylistModel()
    m.add_paths(['x.mp4', 'y.mp4', 'z.mp4'])
    m.set_current(2)
    assert m.insert_after('x.mp4', 'x.vmde', protected=True) == 1
    assert [e.path for e in m.entries()] == ['x.mp4', 'x.vmde', 'y.mp4', 'z.mp4']
    assert m.entries()[1].protected is True
    assert m.current_entry().path == 'z.mp4'


def test_insert_after_missing_anchor_appends_and_dedups():
    m = PlaylistModel()
    m.add_paths(['x.mp4'])
    assert m.insert_after('gone.mp4', 'n.vmde') == 1
    assert m.insert_after('x.mp4', 'n.vmde') is None


def test_protected_flag_defaults_and_mark():
    m = PlaylistModel()
    m.add_paths(['x.mp4'])
    assert m.entries()[0].protected is None
    m.mark_protected(0, False)
    assert m.entries()[0].protected is False


# --- AppSettings collection salt / key check -------------------------------- #

@pytest.fixture
def mock_qs():
    with patch('player.settings.QSettings') as MockQS:
        inst = MagicMock()
        MockQS.return_value = inst
        yield inst


@pytest.mark.parametrize('raw, expected', [
    ('00' * 16, b'\0' * 16),
    ('', None),
    ('zz', None),
    ('00' * 8, None),       # wrong length
    (None, None),
])
def test_vmde_salt_parsing(mock_qs, raw, expected):
    mock_qs.value.return_value = raw
    s = AppSettings()
    assert s.vmde_salt() == expected
    assert s.vmde_key_check() == expected


def test_vmde_salt_stored_as_hex(mock_qs):
    AppSettings().set_vmde_salt(b'\x01' * 16)
    mock_qs.setValue.assert_called_with('vmde_salt', '01' * 16)
