"""Playlist data model — ordering, navigation, repeat / shuffle.

Pure Python, no Qt. The controller layer (``playlist_controller``) owns the Qt
wiring and the filesystem checks; this module only tracks the queue and answers
"what plays next".
"""

import os
import random
from dataclasses import dataclass
from enum import IntEnum


class RepeatMode(IntEnum):
    OFF = 0   # stop after the last item
    ALL = 1   # wrap around to the first item
    ONE = 2   # repeat the current item forever


@dataclass
class PlaylistEntry:
    path: str
    missing: bool = False
    motion: 'bool | None' = None   # None = not analyzed, True = motion, False = no motion
    motion_ms: 'int | None' = None  # position of detected motion start, if any
    protected: 'bool | None' = None  # .vmde file? None = not checked yet (controller fills it)


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


class PlaylistModel:
    def __init__(self, rng: 'random.Random | None' = None):
        self._entries: list = []
        self._current: 'int | None' = None
        self._order: list = []
        self.repeat: RepeatMode = RepeatMode.OFF
        self.shuffle: bool = False
        self._rng = rng or random.Random()

    # ------------------------------------------------------------------ #
    # Introspection
    # ------------------------------------------------------------------ #

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> list:
        return list(self._entries)

    def current_index(self):
        return self._current

    def current_entry(self):
        if self._current is None or not (0 <= self._current < len(self._entries)):
            return None
        return self._entries[self._current]

    # ------------------------------------------------------------------ #
    # Mutation
    # ------------------------------------------------------------------ #

    def add_paths(self, paths) -> int:
        """Append new paths, skipping ones already queued. Returns count added."""
        seen = {_norm(e.path) for e in self._entries}
        added = 0
        for p in paths:
            key = _norm(p)
            if key in seen:
                continue
            seen.add(key)
            self._entries.append(PlaylistEntry(p))
            added += 1
        if added:
            self._rebuild_order()
        return added

    def insert_after(self, anchor_path: str, path: str, protected=None):
        """Insert ``path`` right after the entry for ``anchor_path`` (appended
        if the anchor is gone). Returns the new index, or ``None`` if ``path``
        is already queued."""
        key = _norm(path)
        if any(_norm(e.path) == key for e in self._entries):
            return None
        akey = _norm(anchor_path)
        pos = len(self._entries)
        for i, e in enumerate(self._entries):
            if _norm(e.path) == akey:
                pos = i + 1
                break
        cur_path = self.current_entry().path if self.current_entry() else None
        self._entries.insert(pos, PlaylistEntry(path, protected=protected))
        self._resync_current(cur_path)
        self._rebuild_order()
        return pos

    def remove(self, indices) -> None:
        drop = {i for i in indices if 0 <= i < len(self._entries)}
        if not drop:
            return
        cur_path = self.current_entry().path if self.current_entry() else None
        self._entries = [e for i, e in enumerate(self._entries) if i not in drop]
        self._resync_current(cur_path)
        self._rebuild_order()

    def clear(self) -> None:
        self._entries = []
        self._current = None
        self._order = []

    def move(self, src: int, dst: int) -> None:
        n = len(self._entries)
        if not (0 <= src < n) or not (0 <= dst < n) or src == dst:
            return
        cur_path = self.current_entry().path if self.current_entry() else None
        entry = self._entries.pop(src)
        self._entries.insert(dst, entry)
        self._resync_current(cur_path)
        self._rebuild_order()

    def reorder(self, ordered_paths) -> None:
        """Rearrange entries to match ``ordered_paths`` (from a drag reorder)."""
        if len(ordered_paths) != len(self._entries):
            return
        buckets: dict = {}
        for e in self._entries:
            buckets.setdefault(e.path, []).append(e)
        cur_path = self.current_entry().path if self.current_entry() else None
        new: list = []
        for p in ordered_paths:
            bucket = buckets.get(p)
            if bucket:
                new.append(bucket.pop(0))
        for leftover in buckets.values():   # safety: keep anything unmatched
            new.extend(leftover)
        if len(new) == len(self._entries):
            self._entries = new
        self._resync_current(cur_path)
        self._rebuild_order()

    def set_current(self, index) -> None:
        if index is None:
            self._current = None
        elif 0 <= index < len(self._entries):
            self._current = index

    def mark_missing(self, index: int, missing: bool = True) -> None:
        if 0 <= index < len(self._entries):
            self._entries[index].missing = missing

    def mark_motion(self, index: int, has_motion: 'bool | None',
                     motion_ms: 'int | None' = None) -> None:
        if 0 <= index < len(self._entries):
            self._entries[index].motion = has_motion
            self._entries[index].motion_ms = motion_ms

    def mark_protected(self, index: int, protected: 'bool | None') -> None:
        if 0 <= index < len(self._entries):
            self._entries[index].protected = protected

    def clear_motion(self) -> None:
        for e in self._entries:
            e.motion = None
            e.motion_ms = None

    def current_motion_ms(self):
        entry = self.current_entry()
        return entry.motion_ms if entry else None

    def set_repeat(self, mode: RepeatMode) -> None:
        self.repeat = RepeatMode(mode)

    def set_shuffle(self, on: bool) -> None:
        self.shuffle = bool(on)
        self._rebuild_order()

    # ------------------------------------------------------------------ #
    # Navigation
    # ------------------------------------------------------------------ #

    def next_index(self):
        return self._step(+1)

    def prev_index(self):
        return self._step(-1)

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _sequence(self) -> list:
        return list(self._order) if self.shuffle else list(range(len(self._entries)))

    def _step(self, direction: int):
        n = len(self._entries)
        if n == 0:
            return None
        seq = self._sequence()
        if self._current is None:
            return seq[0] if direction > 0 else seq[-1]
        if self.repeat == RepeatMode.ONE:
            return self._current
        try:
            pos = seq.index(self._current)
        except ValueError:
            return seq[0] if direction > 0 else seq[-1]

        nxt = pos + direction
        if 0 <= nxt < n:
            return seq[nxt]
        if self.repeat == RepeatMode.ALL:
            if self.shuffle:
                self._rebuild_order()
                seq = list(self._order)
            return seq[nxt % n]
        return None

    def _rebuild_order(self) -> None:
        self._order = list(range(len(self._entries)))
        if self.shuffle:
            self._rng.shuffle(self._order)

    def _resync_current(self, cur_path) -> None:
        if cur_path is None:
            self._current = None
            return
        for i, e in enumerate(self._entries):
            if e.path == cur_path:
                self._current = i
                return
        self._current = None
