import pytest

from player import media_info as mi
from player.i18n import set_language
import player.locales.ru as ru
import player.locales.uk as uk


MP4_FORMAT = 'mov,mp4,m4a,3gp,3g2,mj2'

VIDEO = {'type': 'video', 'selected': True, 'codec': 'h264', 'codec-profile': 'Main',
         'demux-bitrate': 4651552}
AUDIO = {'type': 'audio', 'selected': True, 'codec': 'aac', 'codec-profile': 'LC',
         'demux-channels': 'stereo', 'demux-channel-count': 2,
         'demux-samplerate': 44100, 'demux-bitrate': 320000}
VPARAMS = {'pixelformat': 'yuv420p', 'w': 576, 'h': 1024, 'par': 1.0,
           'primaries': 'bt.709', 'gamma': 'bt.1886', 'rotate': 0}


# ---------------------------------------------------------------- container

@pytest.mark.parametrize('fmt, path, expected', [
    (MP4_FORMAT, 'a.mp4', 'MP4'),
    (MP4_FORMAT, 'a.MOV', 'MOV'),
    (MP4_FORMAT, 'a.m4v', 'MP4'),
    (MP4_FORMAT, 'a.vmde', 'MP4'),
    (MP4_FORMAT, '', 'MP4'),
    ('mkv', 'a.mkv', 'MKV'),
    ('mkv', 'a.webm', 'WebM'),
    ('matroska,webm', 'a.webm', 'WebM'),
    ('matroska,webm', 'a.mkv', 'MKV'),
    ('mpegts', 'a.ts', 'TS'),
    ('avi', 'a.avi', 'AVI'),
    ('asf', 'a.wmv', 'ASF'),
    ('weird', 'a.x', 'WEIRD'),
    ('', 'a.mp4', ''),
    (None, 'a.mp4', ''),
])
def test_container_label(fmt, path, expected):
    assert mi.container_label(fmt, path) == expected


@pytest.mark.parametrize('codec, expected', [
    ('h264', 'H.264'), ('hevc', 'HEVC'), ('av1', 'AV1'), ('vp9', 'VP9'),
    ('mpeg2video', 'MPEG-2'), ('pcm_s16le', 'PCM'), ('aac', 'AAC'),
    ('wmv3', 'WMV3'), ('', ''), (None, ''),
])
def test_codec_label(codec, expected):
    assert mi.codec_label(codec) == expected


# ---------------------------------------------------------------- tracks

def test_selected_track_skips_unselected_and_albumart():
    tl = [{'type': 'video', 'selected': False, 'codec': 'mjpeg'},
          {'type': 'video', 'selected': True, 'albumart': True, 'codec': 'png'},
          {'type': 'video', 'selected': True, 'codec': 'hevc'}]
    assert mi.selected_track(tl, 'video')['codec'] == 'hevc'
    assert mi.selected_track(tl, 'audio') is None
    assert mi.selected_track(None, 'video') is None


def test_track_count():
    tl = [AUDIO, dict(AUDIO, selected=False), {'type': 'sub'}, VIDEO]
    assert mi.track_count(tl, 'audio') == 2
    assert mi.track_count(tl, 'sub') == 1
    assert mi.track_count([], 'sub') == 0


# ---------------------------------------------------------------- params

@pytest.mark.parametrize('pf, depth', [
    ('yuv420p', 8), ('nv12', 8), ('yuv420p10', 10), ('yuv420p10le', 10),
    ('yuv444p12be', 12), ('p010', 10), ('p016', 16), ('', 0), (None, 0),
])
def test_bit_depth(pf, depth):
    assert mi.bit_depth(pf) == depth


@pytest.mark.parametrize('gamma, expected', [
    ('pq', 'HDR10 (PQ)'), ('hlg', 'HLG'), ('bt.1886', 'SDR'), ('', ''), (None, ''),
])
def test_dynamic_range(gamma, expected):
    assert mi.dynamic_range(gamma) == expected


def test_formatters():
    assert mi.fmt_bitrate(4651552) == '4.65 Mbps'
    assert mi.fmt_bitrate(320000) == '320 kbps'
    assert mi.fmt_bitrate(0) == ''
    assert mi.fmt_bitrate(None) == ''
    assert mi.fmt_size(500 * 1024) == '500 KB'
    assert mi.fmt_size(int(9.8 * 1024 ** 2)) == '9.8 MB'
    assert mi.fmt_size(3 * 1024 ** 3) == '3.00 GB'
    assert mi.fmt_size(None) == ''
    assert mi.fmt_duration(16583) == '0:16'
    assert mi.fmt_duration(3_725_000) == '1:02:05'
    assert mi.fmt_duration(0) == ''


# ---------------------------------------------------------------- bitrate

def test_video_bitrate_prefers_container_value():
    assert mi.video_bitrate([VIDEO], file_size=10**9, duration_ms=1000) == (4651552.0, False)


def test_video_bitrate_falls_back_to_file_average():
    v = dict(VIDEO)
    del v['demux-bitrate']
    bps, avg = mi.video_bitrate([v], file_size=1_000_000, duration_ms=8000)
    assert avg is True
    assert bps == pytest.approx(1_000_000)


def test_video_bitrate_unknown():
    assert mi.video_bitrate([], file_size=None, duration_ms=0) == (0.0, False)
    assert mi.video_bitrate([], file_size=100, duration_ms=0) == (0.0, False)


# ---------------------------------------------------------------- status line

def test_status_parts_full():
    assert mi.status_parts(MP4_FORMAT, [VIDEO, AUDIO], 'a.mp4', 576, 1024, 29.97003) == \
        ['MP4', 'H.264', '576×1024', '29.970 FPS']


def test_status_parts_omits_unknown():
    assert mi.status_parts('', [], 'a.mp4', 0, 0, 0.0) == []
    assert mi.status_parts('mkv', [], 'a.mkv', 1920, 1080, 0.0) == ['MKV', '1920×1080']


# ---------------------------------------------------------------- tooltip

def _rows(**kw):
    args = dict(path='a.mp4', file_format=MP4_FORMAT, track_list=[VIDEO, AUDIO],
                video_params=VPARAMS, duration_ms=16583, file_size=int(9.8 * 1024 ** 2))
    args.update(kw)
    return dict(mi.tooltip_rows(**args))


def test_tooltip_rows_typical_sdr_file():
    r = _rows()
    assert r['Container'] == 'MP4'
    assert r['Video'] == 'H.264 (Main)'
    assert r['Color depth'] == '8-bit (yuv420p)'
    assert r['Dynamic range'] == 'SDR, bt.709'
    assert r['Bitrate'] == '4.65 Mbps'
    assert r['Audio'] == 'AAC LC, stereo, 44.1 kHz, 320 kbps'
    assert r['Duration'] == '0:16'
    assert r['File size'] == '9.8 MB'
    assert r['Dropped frames'] == '0 (decoder: 0)'
    # only shown when relevant
    for k in ('Anamorphic', 'Rotation', 'Tracks'):
        assert k not in r


def test_tooltip_rows_optional_rows():
    vp = dict(VPARAMS, pixelformat='yuv420p10', gamma='pq', primaries='bt.2020',
              par=4 / 3, w=720, h=576, rotate=90)
    tl = [VIDEO, AUDIO, dict(AUDIO, selected=False), {'type': 'sub'}]
    r = _rows(video_params=vp, track_list=tl, protected=True,
              frame_drops=3, decoder_drops=1)
    assert r['Container'] == 'MP4 🔒 (.vmde)'
    assert r['Color depth'] == '10-bit (yuv420p10)'
    assert r['Dynamic range'] == 'HDR10 (PQ), bt.2020'
    assert r['Anamorphic'] == 'stored 720×576, pixel aspect 1.333'
    assert r['Rotation'] == '90°'
    assert r['Tracks'] == 'audio: 2, subtitles: 1'
    assert r['Dropped frames'] == '3 (decoder: 1)'


def test_tooltip_rows_no_audio_and_average_bitrate():
    v = dict(VIDEO)
    del v['demux-bitrate']
    r = _rows(track_list=[v], file_size=1_000_000, duration_ms=8000)
    assert r['Audio'] == 'none'
    assert r['Bitrate'] == '1.00 Mbps (file average)'


def test_tooltip_rows_translated():
    set_language('ru')
    r = _rows()
    assert r['Битрейт'] == '4.65 Мбит/с'
    assert r['Аудио'] == 'AAC LC, stereo, 44.1 кГц, 320 кбит/с'


MEDIA_KEYS = [
    'Container', 'Video', 'Color depth', 'Dynamic range', 'Anamorphic',
    'stored {}×{}, pixel aspect {:.3f}', 'Rotation', 'Bitrate', '(file average)',
    'Audio', 'none', 'Tracks', 'audio: {}, subtitles: {}', 'Duration', 'File size',
    'Dropped frames', '{} (decoder: {})', '{:.2f} Mbps', '{:.0f} kbps',
    '{:.2f} GB', '{:.1f} MB', '{:.0f} KB', '{:g} kHz',
]


@pytest.mark.parametrize('strings', [ru.STRINGS, uk.STRINGS], ids=['ru', 'uk'])
def test_media_keys_translated(strings):
    for k in MEDIA_KEYS:
        assert k in strings, k
