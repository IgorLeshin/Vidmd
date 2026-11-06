"""Pure formatting of media info for the status bar and its tooltip.

No Qt / mpv here (unit-tested). The raw values are mpv property snapshots
cached by `VideoWidget` observers: `file-format` (str), `track-list` (list of
dicts) and `video-params` (dict).
"""
import os
import re

from player.i18n import tr


_CONTAINER_NAMES = {
    'mp4': 'MP4', 'mov': 'MOV', 'm4a': 'M4A', '3gp': '3GP', '3g2': '3G2',
    'mkv': 'MKV', 'matroska': 'MKV', 'webm': 'WebM',
    'avi': 'AVI', 'flv': 'FLV', 'asf': 'ASF', 'wmv': 'WMV',
    'mpegts': 'TS', 'ts': 'TS', 'm2ts': 'M2TS', 'mpeg': 'MPEG-PS', 'mpg': 'MPEG-PS',
    'ogg': 'OGG', 'ogv': 'OGG',
}

_CODEC_NAMES = {
    # video
    'h264': 'H.264', 'hevc': 'HEVC', 'av1': 'AV1', 'vp8': 'VP8', 'vp9': 'VP9',
    'mpeg4': 'MPEG-4', 'mpeg2video': 'MPEG-2', 'mpeg1video': 'MPEG-1',
    'vc1': 'VC-1', 'prores': 'ProRes', 'mjpeg': 'MJPEG', 'theora': 'Theora',
    # audio
    'aac': 'AAC', 'mp3': 'MP3', 'mp2': 'MP2', 'ac3': 'AC3', 'eac3': 'E-AC3',
    'dts': 'DTS', 'truehd': 'TrueHD', 'opus': 'Opus', 'vorbis': 'Vorbis',
    'flac': 'FLAC', 'alac': 'ALAC',
}


def container_label(file_format: str, path: str = '') -> str:
    """mpv's `file-format` → short container name.

    lavf reports some formats as a comma list (mp4 → 'mov,mp4,m4a,3gp,3g2,mj2');
    the file's own extension picks the entry when it is in the list, else mp4
    is preferred (covers `.m4v` and protected `.vmde`), else the first entry.
    """
    if not file_format:
        return ''
    names = [n.strip().lower() for n in file_format.split(',') if n.strip()]
    if not names:
        return ''
    ext = os.path.splitext(path)[1].lstrip('.').lower()
    if ext == 'webm' and ('mkv' in names or 'matroska' in names):
        name = 'webm'
    elif ext in names:
        name = ext
    elif 'mp4' in names:
        name = 'mp4'
    else:
        name = names[0]
    return _CONTAINER_NAMES.get(name, name.upper())


def codec_label(codec: str) -> str:
    """ffmpeg codec id ('h264', 'pcm_s16le') → display name."""
    if not codec:
        return ''
    c = codec.lower()
    if c.startswith('pcm_'):
        return 'PCM'
    return _CODEC_NAMES.get(c, codec.upper())


def selected_track(track_list, kind: str):
    """The selected track of `kind` ('video' / 'audio' / 'sub'), or None."""
    for t in track_list or ():
        if t.get('type') == kind and t.get('selected') and not t.get('albumart'):
            return t
    return None


def track_count(track_list, kind: str) -> int:
    return sum(1 for t in track_list or ()
               if t.get('type') == kind and not t.get('albumart'))


def bit_depth(pixelformat: str) -> int:
    """'yuv420p' → 8, 'yuv420p10' / 'yuv420p10le' → 10, 'p010' → 10. 0 = unknown."""
    if not pixelformat:
        return 0
    pf = pixelformat.lower()
    m = re.fullmatch(r'p0?(\d{2})', pf)      # p010 / p016 (semi-planar)
    if m:
        return int(m.group(1))
    m = re.search(r'p(\d{1,2})(le|be)?$', pf)
    if m:
        return int(m.group(1))
    return 8


def dynamic_range(gamma: str) -> str:
    g = (gamma or '').lower()
    if g == 'pq':
        return 'HDR10 (PQ)'
    if g == 'hlg':
        return 'HLG'
    return 'SDR' if g else ''


def fmt_bitrate(bps) -> str:
    if not bps or bps <= 0:
        return ''
    if bps >= 1_000_000:
        return tr('{:.2f} Mbps').format(bps / 1_000_000)
    return tr('{:.0f} kbps').format(bps / 1000)


def fmt_size(n) -> str:
    if n is None or n < 0:
        return ''
    if n >= 1024 ** 3:
        return tr('{:.2f} GB').format(n / 1024 ** 3)
    if n >= 1024 ** 2:
        return tr('{:.1f} MB').format(n / 1024 ** 2)
    return tr('{:.0f} KB').format(n / 1024)


def fmt_duration(ms) -> str:
    if not ms or ms <= 0:
        return ''
    s = int(ms // 1000)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f'{h}:{m:02d}:{sec:02d}' if h else f'{m}:{sec:02d}'


def video_bitrate(track_list, file_size=None, duration_ms=0):
    """(bps, is_average).

    Prefer the video track's bitrate as stored in the container (`demux-bitrate`);
    if the file doesn't carry one (e.g. MKV), fall back to the whole file's
    average: size × 8 / duration (includes audio).
    """
    vt = selected_track(track_list, 'video')
    br = vt.get('demux-bitrate') if vt else None
    if br:
        return float(br), False
    if file_size and duration_ms and duration_ms > 0:
        return file_size * 8 / (duration_ms / 1000.0), True
    return 0.0, False


def status_parts(file_format, track_list, path, w, h, fps) -> list:
    """['MP4', 'H.264', '1920×1080', '29.970 FPS'] — unknown parts omitted."""
    parts = []
    c = container_label(file_format, path)
    if c:
        parts.append(c)
    vt = selected_track(track_list, 'video')
    if vt:
        v = codec_label(vt.get('codec', ''))
        if v:
            parts.append(v)
    if w > 0 and h > 0:
        parts.append(f'{w}×{h}')
    if fps:
        parts.append(f'{fps:.3f} FPS')
    return parts


def _audio_text(t) -> str:
    bits = [codec_label(t.get('codec', ''))]
    prof = t.get('codec-profile')
    if prof and prof.lower() not in ('unknown',):
        bits[0] += f' {prof}'
    ch = t.get('demux-channels') or (
        f"{t['demux-channel-count']} ch" if t.get('demux-channel-count') else '')
    if ch:
        bits.append(ch)
    sr = t.get('demux-samplerate')
    if sr:
        bits.append(tr('{:g} kHz').format(sr / 1000))
    br = t.get('demux-bitrate')
    if br:
        bits.append(fmt_bitrate(br))
    return ', '.join(b for b in bits if b)


def tooltip_rows(*, path, file_format, track_list, video_params, duration_ms,
                 file_size, frame_drops=0, decoder_drops=0, protected=False) -> list:
    """[(label, value), ...] for the status-bar tooltip. Empty values skipped."""
    rows = []
    vp = video_params or {}
    vt = selected_track(track_list, 'video')

    c = container_label(file_format, path)
    if c:
        rows.append((tr('Container'), c + (' 🔒 (.vmde)' if protected else '')))

    if vt:
        v = codec_label(vt.get('codec', ''))
        prof = vt.get('codec-profile')
        if prof and prof.lower() != 'unknown':
            v += f' ({prof})'
        rows.append((tr('Video'), v))

    pf = vp.get('pixelformat')
    if pf:
        rows.append((tr('Color depth'), f'{bit_depth(pf)}-bit ({pf})'))

    dr = dynamic_range(vp.get('gamma'))
    if dr:
        prim = vp.get('primaries')
        rows.append((tr('Dynamic range'), f'{dr}, {prim}' if prim else dr))

    par = vp.get('par')
    if par and abs(par - 1.0) > 0.01 and vp.get('w') and vp.get('h'):
        rows.append((tr('Anamorphic'),
                     tr('stored {}×{}, pixel aspect {:.3f}').format(vp['w'], vp['h'], par)))

    rot = vp.get('rotate')
    if rot:
        rows.append((tr('Rotation'), f'{rot}°'))

    br, avg = video_bitrate(track_list, file_size, duration_ms)
    if br:
        txt = fmt_bitrate(br)
        if avg:
            txt += ' ' + tr('(file average)')
        rows.append((tr('Bitrate'), txt))

    at = selected_track(track_list, 'audio')
    rows.append((tr('Audio'), _audio_text(at) if at else tr('none')))

    na, ns = track_count(track_list, 'audio'), track_count(track_list, 'sub')
    if na > 1 or ns:
        rows.append((tr('Tracks'), tr('audio: {}, subtitles: {}').format(na, ns)))

    d = fmt_duration(duration_ms)
    if d:
        rows.append((tr('Duration'), d))
    s = fmt_size(file_size)
    if s:
        rows.append((tr('File size'), s))

    rows.append((tr('Dropped frames'),
                 tr('{} (decoder: {})').format(frame_drops or 0, decoder_drops or 0)))
    return rows
