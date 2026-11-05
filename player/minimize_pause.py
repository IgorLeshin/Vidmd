"""Pause-on-minimize bookkeeping (pure logic, no Qt).

Remembers whether minimizing the window interrupted playback / frame walk so
that restoring the window resumes exactly what was running — and nothing the
user had paused themselves.
"""

from typing import Tuple


class MinimizePause:
    def __init__(self) -> None:
        self._active = False
        self._resume_play = False
        self._resume_walk = False

    def on_minimized(self, is_playing: bool, is_walking: bool) -> Tuple[bool, bool]:
        """Return (pause_playback, suspend_walk) the caller should perform."""
        if self._active:
            return False, False
        self._active = True
        self._resume_play = is_playing
        self._resume_walk = is_walking
        return is_playing, is_walking

    def on_restored(self, is_playing: bool) -> Tuple[bool, bool]:
        """Return (resume_playback, resume_walk) the caller should perform."""
        if not self._active:
            return False, False
        play = self._resume_play and not is_playing
        walk = self._resume_walk
        self.reset()
        return play, walk

    def reset(self) -> None:
        """Forget any pending resume (e.g. the file was stopped or replaced)."""
        self._active = False
        self._resume_play = False
        self._resume_walk = False
