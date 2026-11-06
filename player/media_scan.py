"""Video-file recognition and recursive folder scanning.

Pure helpers with no Qt / mpv dependency so they stay unit-testable. Moved out
of ``main_window`` so the playlist scanner and the drag & drop handler share one
definition of "what counts as a video file".
"""

import mimetypes
import os
import re

# Lower-case extensions that are accepted without content probing. Superset of
# the file-dialog filter in ``main_window._video_filter``.
KNOWN_VIDEO_EXTS = frozenset({
    '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm',
    '.ts', '.m2ts', '.m4v', '.3gp', '.ogv', '.mpg', '.mpeg',
    '.m2v', '.mts', '.vob', '.rm', '.rmvb', '.divx', '.xvid',
    '.vmde',   # Vidmd-protected (player.vmde); recognized by magic too
})

# Safety cap so a huge / networked tree can't wedge the scan.
MAX_SCAN_FILES = 5000


def is_video_file(path: str) -> bool:
    """True if ``path`` has a recognized video extension (no disk access)."""
    return os.path.splitext(path)[1].lower() in KNOWN_VIDEO_EXTS


def probe_video_content(path: str) -> bool:
    """Fallback recognizer for files with an unknown / missing extension.

    Tries the MIME type first, then sniffs the first 16 bytes for common
    container magic signatures.
    """
    mime, _ = mimetypes.guess_type(path)
    if mime and mime.startswith('video/'):
        return True
    try:
        with open(path, 'rb') as f:
            h = f.read(16)
    except OSError:
        return False
    n = len(h)
    if n >= 8 and h[:8] == b'VIDMDENC':
        return True  # Vidmd-protected .vmde (any extension)
    if n >= 8 and h[4:8] in (b'ftyp', b'wide', b'mdat', b'moov'):
        return True  # MP4 / MOV / M4V
    if n >= 4 and h[:4] == b'\x1a\x45\xdf\xa3':
        return True  # MKV / WebM
    if n >= 12 and h[:4] == b'RIFF' and h[8:12] == b'AVI ':
        return True  # AVI
    if n >= 4 and h[:4] in (b'\x00\x00\x01\xba', b'\x00\x00\x01\xb3'):
        return True  # MPEG-PS / MPEG video
    if n >= 4 and h[:4] == b'FLV\x01':
        return True  # FLV
    if n >= 4 and h[:4] == b'\x30\x26\xb2\x75':
        return True  # WMV / ASF
    return False


_NUM_RE = re.compile(r'(\d+)')


def natural_key(text: str):
    """Sort key that orders embedded numbers numerically ('f2' before 'f10')."""
    return [int(part) if part.isdigit() else part.lower()
            for part in _NUM_RE.split(text)]


def scan_folder(root: str, limit: int = MAX_SCAN_FILES) -> list:
    """Walk ``root`` recursively and return video-file paths, naturally sorted.

    Stops after ``limit`` files. Unreadable sub-directories are skipped.
    """
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort(key=natural_key)
        for name in sorted(filenames, key=natural_key):
            if is_video_file(name):
                found.append(os.path.join(dirpath, name))
                if len(found) >= limit:
                    return found
    return found
