import json
import os

import pytest

from player.playlist_io import (
    SCHEMA_VERSION, LoadedPlaylist, to_json, from_json, looks_like_playlist,
)

_ALWAYS = lambda _p: True
_NEVER = lambda _p: False


# --- to_json ------------------------------------------------------------- #

def test_to_json_uses_relative_paths_for_same_drive():
    pl = r'C:\videos\set\playlist.vidmd.json'
    paths = [r'C:\videos\set\a.mp4', r'C:\videos\set\sub\b.mp4']

    doc = json.loads(to_json(paths, pl, repeat='all', shuffle=True))

    assert doc['vidmd_playlist'] == SCHEMA_VERSION
    assert doc['repeat'] == 'all'
    assert doc['shuffle'] is True
    assert doc['path_mode'] == 'relative'
    assert [it['path'] for it in doc['items']] == ['a.mp4', 'sub/b.mp4']


def test_to_json_keeps_absolute_path_for_other_drive():
    pl = r'C:\lists\playlist.vidmd.json'
    doc = json.loads(to_json([r'D:\archive\b.mp4'], pl, repeat='off', shuffle=False))

    assert doc['path_mode'] == 'absolute'
    assert doc['items'][0]['path'] == 'D:/archive/b.mp4'


def test_to_json_unknown_repeat_falls_back_to_off():
    doc = json.loads(to_json([], r'C:\p.json', repeat='bogus', shuffle=False))
    assert doc['repeat'] == 'off'


# --- from_json --------------------------------------------------------- #

def test_from_json_resolves_relative_against_playlist_dir():
    pl = r'C:\videos\set\playlist.vidmd.json'
    text = json.dumps({'vidmd_playlist': 1,
                       'items': [{'path': 'a.mp4'}, {'path': 'sub/b.mp4'}]})

    loaded = from_json(text, pl, exists=_ALWAYS)

    assert loaded.items == [os.path.normpath(r'C:\videos\set\a.mp4'),
                            os.path.normpath(r'C:\videos\set\sub\b.mp4')]


def test_from_json_keeps_absolute_entries():
    text = json.dumps({'vidmd_playlist': 1, 'items': [{'path': 'D:/x/b.mp4'}]})
    loaded = from_json(text, r'C:\p.json', exists=_ALWAYS)
    assert loaded.items == [os.path.normpath(r'D:\x\b.mp4')]


def test_from_json_basename_fallback_when_primary_missing():
    pl = r'C:\new\playlist.vidmd.json'
    # stored as an absolute path from the old location; only the basename in the
    # playlist folder actually exists now.
    present = os.path.normpath(r'C:\new\b.mp4')
    text = json.dumps({'vidmd_playlist': 1, 'items': [{'path': 'C:/old/b.mp4'}]})

    loaded = from_json(text, pl, exists=lambda p: p == present)

    assert loaded.items == [present]


def test_from_json_unresolved_returns_best_guess_path():
    pl = r'C:\videos\playlist.vidmd.json'
    text = json.dumps({'vidmd_playlist': 1, 'items': [{'path': 'gone.mp4'}]})

    loaded = from_json(text, pl, exists=_NEVER)

    assert loaded.items == [os.path.normpath(r'C:\videos\gone.mp4')]


def test_from_json_reads_repeat_and_shuffle():
    text = json.dumps({'vidmd_playlist': 1, 'repeat': 'one', 'shuffle': True,
                       'items': []})
    loaded = from_json(text, r'C:\p.json', exists=_ALWAYS)
    assert (loaded.repeat, loaded.shuffle) == ('one', True)


def test_from_json_defaults_for_missing_fields():
    loaded = from_json(json.dumps({'vidmd_playlist': 1}), r'C:\p.json')
    assert loaded == LoadedPlaylist(items=[], repeat='off', shuffle=False)


@pytest.mark.parametrize('text', ['not json at all', '{"items": []}', '[]', 'null',
                                  '{"vidmd_playlist": true}'])
def test_from_json_rejects_bad_documents(text):
    with pytest.raises(ValueError):
        from_json(text, r'C:\p.json')


# --- round trip ------------------------------------------------------- #

def test_round_trip_preserves_items_repeat_shuffle():
    pl = r'C:\videos\set\playlist.vidmd.json'
    paths = [r'C:\videos\set\a.mp4', r'C:\videos\set\deep\c.mkv']

    text = to_json(paths, pl, repeat='all', shuffle=True)
    loaded = from_json(text, pl, exists=_ALWAYS)

    assert loaded.items == [os.path.normpath(p) for p in paths]
    assert loaded.repeat == 'all'
    assert loaded.shuffle is True


# --- looks_like_playlist -------------------------------------------- #

@pytest.mark.parametrize('name, expected', [
    ('queue.vidmd.json', True),
    ('queue.json', True),
    (r'C:\lists\QUEUE.JSON', True),
    ('movie.mp4', False),
    ('notes.txt', False),
])
def test_looks_like_playlist(name, expected):
    assert looks_like_playlist(name) is expected
