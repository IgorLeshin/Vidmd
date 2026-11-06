"""Tests for player.vmde — the protected-video (.vmde) format. Pure logic."""

import os
import random

import pytest

from player import vmde
from player.media_scan import is_video_file, probe_video_content

ITER = 1000   # keep PBKDF2 fast in tests


@pytest.fixture
def ring():
    r = vmde.KeyRing()
    r.add_pin('1234')
    return r


@pytest.fixture
def plain(tmp_path):
    p = tmp_path / 'clip.mp4'
    p.write_bytes(random.Random(7).randbytes(200_003))
    return p


def _encrypt(src, pin='1234', salt=b's' * 16):
    dst = vmde.encrypted_name(str(src))
    vmde.encrypt_file(str(src), dst, pin, salt=salt, iterations=ITER)
    return dst


# --- header ---------------------------------------------------------------- #

def test_header_roundtrip():
    h = vmde.VmdeHeader(ITER, b'a' * 16, b'b' * 16, b'c' * 16, 12345, '.mkv')
    raw = h.pack()
    assert len(raw) == vmde.HEADER_SIZE and raw.startswith(vmde.MAGIC)
    p = vmde.VmdeHeader.parse(raw)
    assert (p.iterations, p.salt, p.iv, p.key_check, p.orig_size, p.orig_ext) == \
        (ITER, b'a' * 16, b'b' * 16, b'c' * 16, 12345, '.mkv')


@pytest.mark.parametrize('raw', [b'', b'NOTVMDE!' + b'\0' * 100])
def test_header_rejects_non_vmde(raw):
    with pytest.raises(vmde.VmdeError):
        vmde.VmdeHeader.parse(raw)


def test_header_rejects_unknown_version():
    raw = bytearray(vmde.VmdeHeader(ITER, b'a' * 16, b'b' * 16, b'c' * 16, 1, '.mp4').pack())
    raw[8] = 99
    with pytest.raises(vmde.VmdeError):
        vmde.VmdeHeader.parse(bytes(raw))


# --- encrypt / read / decrypt ---------------------------------------------- #

def test_encrypted_file_layout(plain):
    dst = _encrypt(plain)
    assert dst.endswith('clip.vmde')
    assert os.path.getsize(dst) == vmde.HEADER_SIZE + plain.stat().st_size
    with open(dst, 'rb') as f:
        f.seek(vmde.HEADER_SIZE)
        assert f.read(1000) != plain.read_bytes()[:1000]   # really encrypted
    h = vmde.read_header(dst)
    assert h.orig_ext == '.mp4' and h.orig_size == plain.stat().st_size


def test_reader_random_access_matches_plaintext(plain, ring):
    data = plain.read_bytes()
    r = vmde.VmdeReader(_encrypt(plain), ring)
    assert r.size == len(data)
    assert r.read(len(data) + 10) == data
    rnd = random.Random(1)
    for _ in range(200):
        off = rnd.randrange(len(data))
        n = rnd.randrange(1, 5000)
        assert r.seek(off) == off
        assert r.read(n) == data[off:off + n]
    r.close()


def test_reader_eof_and_seek_clamp(plain, ring):
    r = vmde.VmdeReader(_encrypt(plain), ring)
    assert r.seek(10 ** 12) == r.size
    assert r.read(100) == b''
    assert r.seek(-5) == 0
    r.close()


def test_reader_wrong_pin(plain):
    dst = _encrypt(plain)
    r = vmde.KeyRing()
    r.add_pin('0000')
    with pytest.raises(vmde.WrongPinError):
        vmde.VmdeReader(dst, r)


def test_decrypt_roundtrip_restores_extension(plain, ring):
    dst = _encrypt(plain)
    out = vmde.decrypted_name(dst, vmde.read_header(dst))
    assert out.endswith('clip (1).mp4')            # clip.mp4 still exists
    vmde.decrypt_file(dst, out, ring)
    assert open(out, 'rb').read() == plain.read_bytes()


def test_encrypt_refuses_already_protected(plain):
    dst = _encrypt(plain)
    with pytest.raises(vmde.VmdeError):
        vmde.encrypt_file(dst, dst + '.x', '1234', iterations=ITER)


def test_cancel_removes_partial_output(plain):
    dst = str(plain) + '.vmde'
    with pytest.raises(vmde.Cancelled):
        vmde.encrypt_file(str(plain), dst, '1234', iterations=ITER, cancel=lambda: True)
    assert not os.path.exists(dst)


def test_encrypt_does_not_overwrite(plain, tmp_path):
    dst = tmp_path / 'exists.vmde'
    dst.write_bytes(b'keep')
    with pytest.raises(FileExistsError):
        vmde.encrypt_file(str(plain), str(dst), '1234', iterations=ITER)
    assert dst.read_bytes() == b'keep'


def test_progress_reports_total(plain):
    seen = []
    vmde.encrypt_file(str(plain), str(plain) + '.vmde', '1234', iterations=ITER,
                      progress=lambda d, t: seen.append((d, t)))
    assert seen[-1] == (plain.stat().st_size, plain.stat().st_size)


# --- keyring ---------------------------------------------------------------- #

def test_keyring_try_pin_remembers_only_correct(plain):
    h = vmde.read_header(_encrypt(plain))
    r = vmde.KeyRing()
    assert r.try_pin('9999', h) is None and not r.has_pins()
    assert r.try_pin('1234', h) is not None
    assert r.key_for(h) is not None


def test_keyring_multiple_pins(tmp_path, plain):
    a = vmde.read_header(_encrypt(plain, pin='1111', salt=b'x' * 16))
    other = tmp_path / 'b.mp4'
    other.write_bytes(b'hello' * 100)
    b = vmde.read_header(_encrypt(other, pin='2222', salt=b'y' * 16))
    r = vmde.KeyRing()
    r.add_pin('1111')
    r.add_pin('2222')
    assert r.key_for(a) is not None and r.key_for(b) is not None


# --- naming / recognition --------------------------------------------------- #

def test_unique_path():
    taken = {'v.mp4', 'v (1).mp4'}
    assert vmde.unique_path('v.mp4', exists=taken.__contains__) == 'v (2).mp4'
    assert vmde.unique_path('w.mp4', exists=taken.__contains__) == 'w.mp4'


def test_recognized_by_magic_regardless_of_extension(plain, tmp_path):
    dst = _encrypt(plain)
    renamed = tmp_path / 'renamed.dat'
    os.rename(dst, renamed)
    assert vmde.is_vmde(str(renamed))
    assert probe_video_content(str(renamed))
    assert not vmde.is_vmde(str(plain))
    assert is_video_file('x.VMDE')
