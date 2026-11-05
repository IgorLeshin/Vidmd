"""Lightweight on/off debug logger for diagnosing seek / frame-step issues.

Logging is disabled by default and toggled from the UI. When enabled it appends
to a file (default: vidmd_debug.log in the application folder, next to main.py)
with a millisecond timestamp relative to the moment logging was turned on.
Thread-safe because mpv callbacks fire on internal threads.
"""

import os
import time
import threading


class _Logger:
    def __init__(self):
        self._enabled = False
        self._fh = None
        self._lock = threading.Lock()
        self._t0 = time.monotonic()
        self.path = None

    def default_path(self) -> str:
        # Place log next to main.py (parent of the player/ package directory)
        _app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(_app_dir, 'vidmd_debug.log')

    def set_enabled(self, on: bool, path: str = None) -> str:
        """Enable/disable logging. Returns the active log path (or None)."""
        with self._lock:
            if on:
                if self._fh is None:
                    p = path or self.default_path()
                    try:
                        self._fh = open(p, 'a', encoding='utf-8')
                        self.path = p
                        self._enabled = True
                        self._t0 = time.monotonic()
                        self._fh.write(
                            '\n===== Vidmd log start %s =====\n'
                            % time.strftime('%Y-%m-%d %H:%M:%S')
                        )
                        self._fh.flush()
                    except OSError:
                        self._fh = None
                        self._enabled = False
                        self.path = None
            else:
                self._enabled = False
                if self._fh is not None:
                    try:
                        self._fh.write('===== Vidmd log stop =====\n')
                        self._fh.close()
                    except OSError:
                        pass
                    self._fh = None
            return self.path if self._enabled else None

    def is_enabled(self) -> bool:
        return self._enabled

    def log(self, msg: str):
        if not self._enabled:
            return
        ts = (time.monotonic() - self._t0) * 1000.0
        line = '[%10.1f ms] %s\n' % (ts, msg)
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.write(line)
                    self._fh.flush()
                except OSError:
                    pass


logger = _Logger()


def log(msg: str):
    logger.log(msg)


def is_enabled() -> bool:
    return logger.is_enabled()
