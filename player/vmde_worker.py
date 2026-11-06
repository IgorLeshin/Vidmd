"""Background encrypt / decrypt of playlist files (.vmde) on a QThread.

Mirrors ``MotionScanWorker``: owned by ``PlaylistController``, driven by a
queued ``run(mode, paths, CryptoJob)`` call, reports per file. All the format
work is in the pure ``player.vmde`` module; this file only loops, verifies, and
reports. Originals are never touched — results always go to a new file next to
the source (``name (1).ext`` on collision).
"""

import os
import threading

from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from player import debug_log, vmde

MODE_ENCRYPT = 'encrypt'
MODE_DECRYPT = 'decrypt'

_VERIFY_BYTES = 64 * 1024


class CryptoJob:
    """Key material for an encrypt run (decrypt uses ``vmde.keyring``)."""
    __slots__ = ('pin', 'salt', 'key', 'iterations')

    def __init__(self, pin='', salt=b'', key=b'', iterations=vmde.DEFAULT_ITERATIONS):
        self.pin = pin
        self.salt = salt
        self.key = key
        self.iterations = iterations


# Per-file outcome codes (``file_done`` signal)
OK = 'ok'
SKIPPED = 'skipped'        # wrong kind of file for this mode (already protected / not protected)
LOCKED = 'locked'          # decrypt: no known PIN unlocks it
FAILED = 'failed'
CANCELLED = 'cancelled'


def _same_edges(read_a, read_b, size) -> bool:
    """Compare the first and last ``_VERIFY_BYTES`` of two readers."""
    for off in (0, max(0, size - _VERIFY_BYTES)):
        n = min(_VERIFY_BYTES, size - off)
        if read_a(off, n) != read_b(off, n):
            return False
    return True


def _verify_encrypted(src: str, dst: str, key_ring: vmde.KeyRing) -> None:
    size = os.path.getsize(src)
    r = vmde.VmdeReader(dst, key_ring)
    try:
        if r.size != size:
            raise vmde.VmdeError('size mismatch after encryption')
        with open(src, 'rb') as f:
            def plain(off, n):
                f.seek(off)
                return f.read(n)

            def enc(off, n):
                r.seek(off)
                return r.read(n)

            if not _same_edges(plain, enc, size):
                raise vmde.VmdeError('verification failed')
    finally:
        r.close()


def _verify_decrypted(src: str, dst: str, key_ring: vmde.KeyRing) -> None:
    r = vmde.VmdeReader(src, key_ring)
    try:
        if os.path.getsize(dst) != r.size:
            raise vmde.VmdeError('size mismatch after decryption')
        with open(dst, 'rb') as f:
            def plain(off, n):
                f.seek(off)
                return f.read(n)

            def enc(off, n):
                r.seek(off)
                return r.read(n)

            if not _same_edges(plain, enc, r.size):
                raise vmde.VmdeError('verification failed')
    finally:
        r.close()


class VmdeWorker(QObject):
    # (src, dst or '', outcome, message)
    file_done = pyqtSignal(str, str, str, str)
    # (file_index 0-based, file_count, bytes_done_total, bytes_total)
    progress = pyqtSignal(int, int, object, object)
    finished = pyqtSignal()

    def __init__(self, key_ring: vmde.KeyRing = None):
        super().__init__()
        self._cancel = threading.Event()
        self._ring = key_ring or vmde.keyring

    def cancel(self) -> None:
        """Thread-safe; call directly from the GUI thread (see
        ``PlaylistController._on_cancel_scan`` for why not via a signal)."""
        self._cancel.set()

    @pyqtSlot(str, list, object)
    def run(self, mode: str, paths: list, job: CryptoJob) -> None:
        self._cancel.clear()
        sizes = []
        for p in paths:
            try:
                sizes.append(os.path.getsize(p))
            except OSError:
                sizes.append(0)
        total = sum(sizes) or 1
        base = 0
        n = len(paths)
        for i, src in enumerate(paths):
            if self._cancel.is_set():
                self.file_done.emit(src, '', CANCELLED, '')
                continue
            self.progress.emit(i, n, base, total)

            def on_bytes(done, _size, _i=i, _base=base):
                self.progress.emit(_i, n, _base + done, total)

            try:
                if mode == MODE_ENCRYPT:
                    dst, outcome, msg = self._encrypt_one(src, job, on_bytes)
                else:
                    dst, outcome, msg = self._decrypt_one(src, on_bytes)
            except vmde.Cancelled:
                dst, outcome, msg = '', CANCELLED, ''
            except Exception as e:                       # never abort the run
                debug_log.log('vmde %s %s: %r' % (mode, src, e))
                dst, outcome, msg = '', FAILED, str(e)
            self.file_done.emit(src, dst, outcome, msg)
            base += sizes[i]
        self.progress.emit(n, n, total, total)
        self.finished.emit()

    # ------------------------------------------------------------------ #

    def _encrypt_one(self, src, job, on_bytes):
        if vmde.is_vmde(src):
            return '', SKIPPED, ''
        dst = vmde.encrypted_name(src)
        vmde.encrypt_file(src, dst, job.pin, salt=job.salt, key=job.key,
                          iterations=job.iterations, progress=on_bytes,
                          cancel=self._cancel.is_set)
        try:
            _verify_encrypted(src, dst, self._ring)
        except Exception:
            _remove_quietly(dst)
            raise
        return dst, OK, ''

    def _decrypt_one(self, src, on_bytes):
        if not vmde.is_vmde(src):
            return '', SKIPPED, ''
        header = vmde.read_header(src)
        if self._ring.key_for(header) is None:
            return '', LOCKED, ''
        dst = vmde.decrypted_name(src, header)
        vmde.decrypt_file(src, dst, self._ring, progress=on_bytes,
                          cancel=self._cancel.is_set)
        try:
            _verify_decrypted(src, dst, self._ring)
        except Exception:
            _remove_quietly(dst)
            raise
        return dst, OK, ''


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass
