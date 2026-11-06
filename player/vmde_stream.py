"""``vidmd://`` mpv stream protocol — feeds .vmde files to mpv, decrypted in memory.

Registered on every ``mpv.MPV`` instance the app creates (main player,
``ThumbnailWorker``, ``MotionScanWorker``); each ``loadfile`` of a
``vidmd://<path>`` URI opens an independent ``VmdeReader``.

We bypass ``mpv.MPV.register_stream_protocol``: its read callback copies the
buffer one byte at a time in a Python loop, far too slow for seek-heavy use.
Here the buffer is filled with a single ``ctypes.memmove``.

Threading: the callbacks run on mpv's internal (demuxer) threads. They only do
file I/O + AES — never call any mpv API or touch Qt — so they cannot deadlock
against the render path (see "Critical threading constraint" in CLAUDE.md).
"""

import ctypes
import os
import itertools
import threading
import time

import mpv

from player import vmde
from player.debug_log import log

PROTOCOL = 'vidmd'
_PREFIX = PROTOCOL + '://'

_MPV_ERROR_LOADING_FAILED = -13
_MPV_ERROR_GENERIC = -20

_lock = threading.Lock()
_readers = {}                    # cookie (int) -> VmdeReader
_ids = itertools.count(1)

# Upper bound for one read callback. mpv may ask for a huge buffer (16+ MiB)
# on every read, but after a seek it typically needs only a few KiB before
# seeking elsewhere. On a badly interleaved MP4 (audio and video chunks tens of
# MiB apart) the demuxer hops between the two regions hundreds of times per
# seek, so filling the full request decrypted GBs per seek (seconds of lag on
# seek / frame-back-step / thumbnails). Short reads are allowed by the
# stream_cb API — mpv simply asks again. 64 KiB measured equal to plain-file
# speed; sequential playback at 64 KiB costs ~100–200 callbacks/s.
_MAX_READ = 64 * 1024

# Diagnostics: a read/seek slower than this is logged (debug log, when on),
# and each stream logs a summary when mpv closes it.
_SLOW_MS = 50.0


class _Stats:
    __slots__ = ('name', 'reads', 'bytes', 'seeks', 'read_s', 'max_read_ms', 'slow')

    def __init__(self, name):
        self.name = name
        self.reads = self.bytes = self.seeks = self.slow = 0
        self.read_s = 0.0
        self.max_read_ms = 0.0


def mpv_path(path: str) -> str:
    """The URI mpv should load for ``path``: ``vidmd://…`` for protected files."""
    if path and not path.startswith(_PREFIX) and vmde.is_vmde(path):
        return _PREFIX + path
    return path


def _reader(cookie):
    with _lock:
        return _readers.get(cookie)


@mpv.StreamReadFn
def _read_cb(cookie, buf, size):
    try:
        t0 = time.perf_counter()
        r = _reader(cookie)
        data = r.read(min(size, _MAX_READ))
        if data:
            ctypes.memmove(buf, data, len(data))
        ms = (time.perf_counter() - t0) * 1000.0
        st = r.stats
        st.reads += 1
        st.bytes += len(data)
        st.read_s += ms / 1000.0
        if ms > st.max_read_ms:
            st.max_read_ms = ms
        if ms > _SLOW_MS:
            st.slow += 1
            log('vmde SLOW read %.0fms size=%d got=%d pos=%d %s'
                % (ms, size, len(data), r.tell(), st.name))
        return len(data)
    except Exception as e:
        log('vmde read error: %r' % e)
        return -1


@mpv.StreamSeekFn
def _seek_cb(cookie, offset):
    try:
        r = _reader(cookie)
        r.stats.seeks += 1
        return r.seek(offset)
    except Exception as e:
        log('vmde seek error: %r' % e)
        return _MPV_ERROR_GENERIC


@mpv.StreamSizeFn
def _size_cb(cookie):
    try:
        return _reader(cookie).size
    except Exception:
        return _MPV_ERROR_GENERIC


@mpv.StreamCloseFn
def _close_cb(cookie):
    with _lock:
        r = _readers.pop(cookie, None)
    if r is not None:
        st = r.stats
        log('vmde close %s: %d reads, %.1f MB, %d seeks, read time %.2fs, '
            'max read %.0fms, slow reads %d'
            % (st.name, st.reads, st.bytes / 1e6, st.seeks, st.read_s,
               st.max_read_ms, st.slow))
        r.close()


@mpv.StreamOpenFn
def _open_cb(_userdata, uri, info):
    try:
        path = uri.decode('utf-8')[len(_PREFIX):]
        reader = vmde.VmdeReader(path)
        reader.stats = _Stats(os.path.basename(path))
    except vmde.WrongPinError:
        log('vmde open: no PIN unlocks %r' % uri)
        return _MPV_ERROR_LOADING_FAILED
    except Exception as e:
        log('vmde open error %r: %r' % (uri, e))
        return _MPV_ERROR_LOADING_FAILED
    cookie = next(_ids)
    with _lock:
        _readers[cookie] = reader
    c = info.contents
    c.cookie = cookie
    c.read = _read_cb
    c.seek = _seek_cb
    c.size = _size_cb
    c.close = _close_cb
    return 0


def register(m: 'mpv.MPV') -> None:
    """Enable ``vidmd://`` on one mpv instance (call right after creating it)."""
    try:
        mpv._mpv_stream_cb_add_ro(m.handle, PROTOCOL.encode('utf-8'),
                                  ctypes.c_void_p(), _open_cb)
    except Exception as e:
        log('vmde register failed: %r' % e)
