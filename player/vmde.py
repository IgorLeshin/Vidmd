"""Protected-video format (``*.vmde``) — pure logic, no Qt / mpv.

A ``.vmde`` file is the original video file byte-for-byte, encrypted with
AES-256-CTR, behind a fixed 4 KiB header. CTR mode lets any byte be decrypted
independently of the others, so a reader can ``seek()`` to an arbitrary offset
in O(1) — mpv/ffmpeg see an ordinary seekable stream and every player feature
(seek, frame-back-step, thumbnails, motion scan) keeps working. Decryption only
ever happens in memory (``VmdeReader``); nothing plaintext is written to disk.

The format is deliberately simple and standard so the Android app can read it
with ``javax.crypto`` (``AES/CTR/NoPadding`` + ``PBKDF2WithHmacSHA256``).

Header layout (little-endian, zero-padded to ``HEADER_SIZE``)::

    0   8   magic          b'VIDMDENC'
    8   2   version        u16  (1)
    10  1   cipher         u8   (1 = AES-256-CTR, 128-bit big-endian counter)
    11  1   kdf            u8   (1 = PBKDF2-HMAC-SHA256)
    12  4   iterations     u32
    16  16  salt
    32  16  iv             initial counter block for payload byte 0
    48  16  key_check      HMAC-SHA256(key, KEY_CHECK_LABEL)[:16]
    64  8   orig_size      u64  plaintext length
    72  1   ext_len        u8
    73  n   orig_ext       UTF-8, e.g. '.mp4' (n <= MAX_EXT_LEN)

Payload byte ``i`` (file offset ``HEADER_SIZE + i``) is plaintext byte ``i``
XOR keystream byte ``i``, where the keystream block ``i // 16`` is
``AES(key, (iv + i // 16) mod 2**128)``.

The file is recognized by its magic, never by its extension.
"""

import hashlib
import hmac
import os
import struct
import threading

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b'VIDMDENC'
VERSION = 1
CIPHER_AES256_CTR = 1
KDF_PBKDF2_SHA256 = 1
HEADER_SIZE = 4096
DEFAULT_ITERATIONS = 600_000
MAX_EXT_LEN = 32
KEY_CHECK_LABEL = b'vidmd-key-check-v1'
VMDE_EXT = '.vmde'

_FIXED = struct.Struct('<8sHBBI16s16s16sQB')   # 73 bytes, then orig_ext
_COPY_CHUNK = 4 * 1024 * 1024


class VmdeError(Exception):
    """Malformed or unsupported .vmde file."""


class WrongPinError(VmdeError):
    """No known PIN unlocks this file."""


class Cancelled(Exception):
    """An encrypt / decrypt run was cancelled; the partial output was removed."""


# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #

class VmdeHeader:
    __slots__ = ('iterations', 'salt', 'iv', 'key_check', 'orig_size', 'orig_ext')

    def __init__(self, iterations, salt, iv, key_check, orig_size, orig_ext):
        self.iterations = iterations
        self.salt = salt
        self.iv = iv
        self.key_check = key_check
        self.orig_size = orig_size
        self.orig_ext = orig_ext

    def pack(self) -> bytes:
        ext = self.orig_ext.encode('utf-8')[:MAX_EXT_LEN]
        fixed = _FIXED.pack(MAGIC, VERSION, CIPHER_AES256_CTR, KDF_PBKDF2_SHA256,
                            self.iterations, self.salt, self.iv, self.key_check,
                            self.orig_size, len(ext))
        return (fixed + ext).ljust(HEADER_SIZE, b'\0')

    @classmethod
    def parse(cls, data: bytes) -> 'VmdeHeader':
        if len(data) < _FIXED.size or data[:8] != MAGIC:
            raise VmdeError('not a .vmde file')
        (_m, version, cipher, kdf, iterations, salt, iv, key_check,
         orig_size, ext_len) = _FIXED.unpack_from(data)
        if version != VERSION or cipher != CIPHER_AES256_CTR or kdf != KDF_PBKDF2_SHA256:
            raise VmdeError('unsupported .vmde version %d/%d/%d' % (version, cipher, kdf))
        if ext_len > MAX_EXT_LEN or iterations < 1:
            raise VmdeError('corrupt .vmde header')
        ext = data[_FIXED.size:_FIXED.size + ext_len].decode('utf-8', 'replace')
        return cls(iterations, salt, iv, key_check, orig_size, ext)


def is_vmde(path: str) -> bool:
    """True if ``path`` starts with the .vmde magic (extension is irrelevant)."""
    try:
        with open(path, 'rb') as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def read_header(path: str) -> VmdeHeader:
    with open(path, 'rb') as f:
        return VmdeHeader.parse(f.read(HEADER_SIZE))


# --------------------------------------------------------------------------- #
# Keys
# --------------------------------------------------------------------------- #

def derive_key(pin: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac('sha256', pin.encode('utf-8'), salt, iterations, 32)


def key_check_value(key: bytes) -> bytes:
    return hmac.new(key, KEY_CHECK_LABEL, hashlib.sha256).digest()[:16]


class KeyRing:
    """Session-only store of the PINs the user has entered.

    Derived keys are cached per ``(pin, salt, iterations)`` so the slow PBKDF2
    runs once per salt per session — files encrypted with the same collection
    salt unlock instantly after the first one. Thread-safe: it is used from the
    Qt thread (PIN prompt) and from mpv's stream threads (open callback).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._pins = []          # most recently added first
        self._keys = {}          # (pin, salt, iterations) -> key

    def add_pin(self, pin: str) -> None:
        with self._lock:
            if pin in self._pins:
                self._pins.remove(pin)
            self._pins.insert(0, pin)

    def clear(self) -> None:
        with self._lock:
            self._pins.clear()
            self._keys.clear()

    def pins(self) -> list:
        with self._lock:
            return list(self._pins)

    def has_pins(self) -> bool:
        with self._lock:
            return bool(self._pins)

    def _key(self, pin, salt, iterations):
        k = (pin, salt, iterations)
        with self._lock:
            key = self._keys.get(k)
        if key is None:
            key = derive_key(pin, salt, iterations)   # slow — outside the lock
            with self._lock:
                self._keys[k] = key
        return key

    def key_for(self, header: VmdeHeader):
        """The key that unlocks ``header``, or ``None`` if no known PIN does."""
        with self._lock:
            pins = list(self._pins)
        for pin in pins:
            key = self._key(pin, header.salt, header.iterations)
            if hmac.compare_digest(key_check_value(key), header.key_check):
                return key
        return None

    def try_pin(self, pin: str, header: VmdeHeader):
        """Check one PIN against ``header``; remember it on success."""
        key = self._key(pin, header.salt, header.iterations)
        if hmac.compare_digest(key_check_value(key), header.key_check):
            self.add_pin(pin)
            return key
        return None


keyring = KeyRing()


# --------------------------------------------------------------------------- #
# Keystream
# --------------------------------------------------------------------------- #

def _crypt_at(key: bytes, iv: bytes, offset: int, data: bytes) -> bytes:
    """XOR ``data`` with the keystream starting at payload ``offset``.

    Encryption and decryption are the same operation in CTR mode.
    """
    block, skip = divmod(offset, 16)
    counter = (int.from_bytes(iv, 'big') + block) % (1 << 128)
    ctx = Cipher(algorithms.AES(key), modes.CTR(counter.to_bytes(16, 'big'))).encryptor()
    if skip:
        ctx.update(b'\0' * skip)
    return ctx.update(data)


class VmdeReader:
    """Seekable, in-memory-decrypting reader over a .vmde file.

    Exposes the mpv stream-protocol surface (``size`` / ``read`` / ``seek`` /
    ``close``). Each mpv stream gets its own reader (own file handle), so
    readers are never shared between threads.
    """

    def __init__(self, path: str, key_ring: KeyRing = None):
        self._f = open(path, 'rb')
        try:
            self.header = VmdeHeader.parse(self._f.read(HEADER_SIZE))
            key = (key_ring or keyring).key_for(self.header)
            if key is None:
                raise WrongPinError(path)
        except Exception:
            self._f.close()
            raise
        self._key = key
        self._iv = self.header.iv
        self.size = self.header.orig_size
        self._pos = 0

    def tell(self) -> int:
        return self._pos

    def seek(self, pos: int) -> int:
        self._pos = max(0, min(int(pos), self.size))
        return self._pos

    def read(self, n: int) -> bytes:
        n = min(int(n), self.size - self._pos)
        if n <= 0:
            return b''
        self._f.seek(HEADER_SIZE + self._pos)
        data = self._f.read(n)
        if not data:
            return b''
        out = _crypt_at(self._key, self._iv, self._pos, data)
        self._pos += len(out)
        return out

    def close(self) -> None:
        try:
            self._f.close()
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Encrypt / decrypt whole files
# --------------------------------------------------------------------------- #

def unique_path(path: str, exists=os.path.exists) -> str:
    """``path`` if free, else ``name (1).ext``, ``name (2).ext``, …"""
    if not exists(path):
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while True:
        cand = '%s (%d)%s' % (root, i, ext)
        if not exists(cand):
            return cand
        i += 1


def encrypted_name(src: str) -> str:
    """Target path for encrypting ``src`` (``video.mp4`` → ``video.vmde``)."""
    return unique_path(os.path.splitext(src)[0] + VMDE_EXT)


def decrypted_name(src: str, header: VmdeHeader) -> str:
    """Target path for decrypting ``src`` (``video.vmde`` → ``video.mp4``)."""
    ext = header.orig_ext or '.mp4'
    return unique_path(os.path.splitext(src)[0] + ext)


def _stream_copy(fin, fout, key, iv, total, progress, cancel):
    done = 0
    while True:
        if cancel is not None and cancel():
            raise Cancelled()
        chunk = fin.read(_COPY_CHUNK)
        if not chunk:
            break
        fout.write(_crypt_at(key, iv, done, chunk))
        done += len(chunk)
        if progress is not None:
            progress(done, total)
    return done


def _write_atomically(dst, writer):
    """Run ``writer(fout)`` into a new ``dst``; delete the partial file on any
    failure. Raises ``FileExistsError`` (and touches nothing) if ``dst`` exists."""
    fout = open(dst, 'xb')       # outside the try: never remove a file we didn't create
    try:
        with fout:
            writer(fout)
    except BaseException:
        try:
            os.remove(dst)
        except OSError:
            pass
        raise


def encrypt_file(src: str, dst: str, pin: str, salt: bytes = None,
                 iterations: int = DEFAULT_ITERATIONS, key: bytes = None,
                 progress=None, cancel=None) -> None:
    """Encrypt ``src`` into a new file ``dst`` (must not exist).

    ``salt`` should be the collection-wide salt so the derived key can be
    cached; ``key`` may be passed pre-derived for ``(pin, salt, iterations)``.
    """
    if is_vmde(src):
        raise VmdeError('already protected')
    salt = salt or os.urandom(16)
    key = key or derive_key(pin, salt, iterations)
    size = os.path.getsize(src)
    header = VmdeHeader(iterations, salt, os.urandom(16), key_check_value(key),
                        size, os.path.splitext(src)[1].lower())

    def writer(fout):
        fout.write(header.pack())
        with open(src, 'rb') as fin:
            done = _stream_copy(fin, fout, key, header.iv, size, progress, cancel)
        if done != size:
            raise VmdeError('source changed while encrypting')

    _write_atomically(dst, writer)


def decrypt_file(src: str, dst: str, key_ring: KeyRing = None,
                 progress=None, cancel=None) -> None:
    """Decrypt the .vmde ``src`` into a new file ``dst`` (must not exist)."""
    with open(src, 'rb') as fin:
        header = VmdeHeader.parse(fin.read(HEADER_SIZE))
        key = (key_ring or keyring).key_for(header)
        if key is None:
            raise WrongPinError(src)

        def writer(fout):
            done = _stream_copy(fin, fout, key, header.iv, header.orig_size,
                                progress, cancel)
            if done != header.orig_size:
                raise VmdeError('truncated .vmde file')

        _write_atomically(dst, writer)


# --------------------------------------------------------------------------- #
# Developer CLI (prototype testing):
#   python -m player.vmde encrypt <file> [--pin 1234]
#   python -m player.vmde decrypt <file> [--pin 1234]
# --------------------------------------------------------------------------- #

def _main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog='python -m player.vmde')
    p.add_argument('action', choices=('encrypt', 'decrypt'))
    p.add_argument('files', nargs='+')
    p.add_argument('--pin', default='1234')
    a = p.parse_args(argv)
    salt = os.urandom(16)
    key = derive_key(a.pin, salt, DEFAULT_ITERATIONS)
    keyring.add_pin(a.pin)
    for src in a.files:
        if a.action == 'encrypt':
            dst = encrypted_name(src)
            encrypt_file(src, dst, a.pin, salt=salt, key=key)
        else:
            dst = decrypted_name(src, read_header(src))
            decrypt_file(src, dst)
        print('%s -> %s' % (src, dst))


if __name__ == '__main__':
    _main()
