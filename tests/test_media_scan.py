import os

import pytest

from player.media_scan import (
    is_video_file, probe_video_content, scan_folder, natural_key, MAX_SCAN_FILES,
)


# --- is_video_file -------------------------------------------------------- #

@pytest.mark.parametrize('name', [
    'a.mp4', 'a.MKV', 'clip.AvI', 'x.webm', 'y.m2ts', 'z.vob',
    r'C:\videos\movie.MOV',
])
def test_is_video_file_accepts_known_extensions(name):
    assert is_video_file(name) is True


@pytest.mark.parametrize('name', [
    'a.txt', 'a.jpg', 'notes.md', 'archive.zip', 'noext', 'a.mp3', 'a.srt',
])
def test_is_video_file_rejects_non_video(name):
    assert is_video_file(name) is False


# --- probe_video_content (magic bytes) -------------------------------- #

@pytest.mark.parametrize('header', [
    b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 8,   # MP4 / MOV
    b'\x1a\x45\xdf\xa3' + b'\x00' * 12,           # MKV / WebM
    b'RIFF\x00\x00\x00\x00AVI \x00\x00',          # AVI
    b'\x00\x00\x01\xba' + b'\x00' * 12,           # MPEG-PS
    b'FLV\x01' + b'\x00' * 12,                    # FLV
    b'\x30\x26\xb2\x75' + b'\x00' * 12,           # WMV / ASF
])
def test_probe_recognizes_container_magic(tmp_path, header):
    p = tmp_path / 'clip.bin'
    p.write_bytes(header)
    assert probe_video_content(str(p)) is True


def test_probe_rejects_plain_text(tmp_path):
    p = tmp_path / 'notes.bin'
    p.write_bytes(b'hello world, not a video')
    assert probe_video_content(str(p)) is False


def test_probe_missing_file_returns_false(tmp_path):
    assert probe_video_content(str(tmp_path / 'nope.bin')) is False


def test_probe_uses_mime_for_known_extension(tmp_path):
    p = tmp_path / 'x.mp4'
    p.write_bytes(b'not really mp4 bytes')
    assert probe_video_content(str(p)) is True   # guessed from .mp4 extension


# --- natural_key -------------------------------------------------------- #

def test_natural_key_orders_numbers_numerically():
    names = ['f10.mp4', 'f2.mp4', 'f1.mp4']
    assert sorted(names, key=natural_key) == ['f1.mp4', 'f2.mp4', 'f10.mp4']


# --- scan_folder ------------------------------------------------------- #

def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'')


def test_scan_folder_finds_videos_recursively_sorted(tmp_path):
    root = str(tmp_path)
    _touch(os.path.join(root, 'b.mp4'))
    _touch(os.path.join(root, 'a.mkv'))
    _touch(os.path.join(root, 'readme.txt'))
    _touch(os.path.join(root, 'sub', 'deep', 'c.avi'))
    _touch(os.path.join(root, 'sub', 'image.png'))

    result = scan_folder(root)

    assert [os.path.basename(p) for p in result] == ['a.mkv', 'b.mp4', 'c.avi']
    assert all(os.path.isabs(p) for p in result)


def test_scan_folder_empty_when_no_videos(tmp_path):
    _touch(os.path.join(str(tmp_path), 'a.txt'))
    assert scan_folder(str(tmp_path)) == []


def test_scan_folder_respects_limit(tmp_path):
    root = str(tmp_path)
    for i in range(10):
        _touch(os.path.join(root, f'v{i:02d}.mp4'))
    assert len(scan_folder(root, limit=4)) == 4


def test_scan_folder_default_limit_is_bounded(tmp_path):
    assert MAX_SCAN_FILES == 5000
