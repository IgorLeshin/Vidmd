"""Playlist file format — serialize / parse the queue to a JSON document.

Pure logic, no Qt / mpv (same rationale as ``media_scan`` and ``playlist_model``)
so it stays unit-testable. ``PlaylistController`` owns the file dialogs and the
model wiring; this module only turns a list of paths into text and back.

The on-disk format is a small JSON object::

    {
      "vidmd_playlist": 1,
      "created": "2026-09-09T12:34:56",
      "path_mode": "relative",
      "repeat": "all",
      "shuffle": false,
      "items": [ { "path": "clips/a.mp4" }, { "path": "D:/archive/b.mp4" } ]
    }

``vidmd_playlist`` is the schema version and doubles as the "this is our file"
marker. Each item's path is written relative to the playlist file's own folder
when the video sits on the same drive, absolute otherwise (see ``to_json``).
Loading resolves each path with a fallback chain so the playlist survives a move
of either the videos or the playlist file where that is still possible.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime

SCHEMA_VERSION = 1

_REPEAT_VALUES = ('off', 'all', 'one')


@dataclass(frozen=True)
class LoadedPlaylist:
    items: list          # resolved, best-effort absolute paths
    repeat: str          # one of _REPEAT_VALUES
    shuffle: bool


def _fwd(path: str) -> str:
    return path.replace(os.sep, '/')


def _same_drive(a: str, b: str) -> bool:
    return os.path.splitdrive(a)[0].lower() == os.path.splitdrive(b)[0].lower()


def to_json(paths, playlist_path: str, *, repeat: str, shuffle: bool) -> str:
    """Serialize ``paths`` to the playlist JSON text.

    Path form is chosen per item: relative to the playlist file's folder when the
    video is on the same drive, absolute (normalized) otherwise. Separators are
    always forward slashes.
    """
    base = os.path.dirname(os.path.abspath(playlist_path))
    items = []
    kinds = set()
    for p in paths:
        p_abs = os.path.abspath(p)
        if _same_drive(p_abs, base):
            stored = _fwd(os.path.relpath(p_abs, base))
            kinds.add('relative')
        else:
            stored = _fwd(os.path.normpath(p_abs))
            kinds.add('absolute')
        items.append({'path': stored})

    path_mode = kinds.pop() if len(kinds) == 1 else ('mixed' if kinds else 'relative')
    doc = {
        'vidmd_playlist': SCHEMA_VERSION,
        'created': datetime.now().isoformat(timespec='seconds'),
        'path_mode': path_mode,
        'repeat': repeat if repeat in _REPEAT_VALUES else 'off',
        'shuffle': bool(shuffle),
        'items': items,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False)


def _resolve(raw: str, base: str, exists) -> str:
    """Best-effort absolute path for one stored entry (see module docstring)."""
    if os.path.isabs(raw):
        cand = os.path.normpath(raw)
    else:
        cand = os.path.normpath(os.path.join(base, raw))
    if exists(cand):
        return cand
    alt = os.path.normpath(os.path.join(base, os.path.basename(raw)))
    if alt != cand and exists(alt):
        return alt
    return cand


def from_json(text: str, playlist_path: str, *, exists=os.path.exists) -> LoadedPlaylist:
    """Parse playlist JSON. Raises ``ValueError`` on bad JSON or a missing marker."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise ValueError(f'not valid JSON: {e}') from e
    marker = data.get('vidmd_playlist') if isinstance(data, dict) else None
    if not isinstance(marker, int) or isinstance(marker, bool):
        raise ValueError('missing "vidmd_playlist" marker')

    base = os.path.dirname(os.path.abspath(playlist_path))
    items = []
    for entry in data.get('items', []):
        raw = entry.get('path') if isinstance(entry, dict) else entry
        if isinstance(raw, str) and raw:
            items.append(_resolve(raw, base, exists))

    repeat = data.get('repeat', 'off')
    if repeat not in _REPEAT_VALUES:
        repeat = 'off'
    return LoadedPlaylist(items, repeat, bool(data.get('shuffle', False)))


def looks_like_playlist(path: str) -> bool:
    """Cheap extension-only check for the drag & drop handler (no disk access)."""
    return path.lower().endswith('.json')
