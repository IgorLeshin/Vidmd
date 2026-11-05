# Vidmd

A lightweight Windows desktop video player built with **PyQt5** and **libmpv**.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)
![Version](https://img.shields.io/badge/version-0.1.0-orange)

## Features

- **Frame-by-frame navigation** — step forward/backward one frame at a time, or auto-walk at a configurable rate
- **AB-loop markers** — set A and B points; mpv handles the loop boundary natively
- **Zoom & pan** — 1×–8× zoom with drag-to-pan; resets with Ctrl+0
- **Progress-bar thumbnail preview** — hover over the seek bar to see a frame preview at that position
- **Frame export** — save the current frame as PNG, JPEG, or WebP (Ctrl+S)
- **Dark / light / auto theme** — follows the Windows system setting automatically
- **Drag & drop** — drop a video file onto the window; unknown extensions are validated by magic bytes
- **Playlist** — dockable queue with recursive folder scan, auto-advance, repeat (off / all / one) and shuffle; save / load as `*.vidmd.json` (Ctrl+L to show)
- **Motion detector mode** — scan the playlist for clips with no motion (highlighted in amber), see where motion starts in the others, and jump straight to it
- **Pause on minimize** — minimizing pauses playback; restoring resumes only if it was playing before
- **Configurable seek step, playback speed, and frame interval**
- **Debug log** — toggleable structured log with millisecond timestamps
- **i18n** — UI available in English, Russian, and Ukrainian

## Download

Grab the latest pre-built zip from [Releases](https://github.com/igorleshin/vidmd/releases), unzip, run `vidmd.exe`. No Python or pip required.

## Requirements

- Windows 10/11
- Python 3.8+
- `libmpv-2.dll` — download a dev build from [sourceforge.net/projects/mpv-player-windows/files/libmpv](https://sourceforge.net/projects/mpv-player-windows/files/libmpv/) and place it in the project's `lib/` folder

## Installation

```bash
git clone https://github.com/igorleshin/vidmd.git
cd vidmd
pip install -r requirements.txt
```

Place `libmpv-2.dll` into the `lib/` directory (create it if it doesn't exist).

## Running

```bash
python main.py
# or
run.bat
```

## Building a standalone distribution

Requires `lib\libmpv-2.dll` to be present (see Requirements above).

```bat
build.bat
```

Output: `dist\vidmd\` — zip this folder and attach to a GitHub Release.

## Keyboard shortcuts

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `Left` / `Right` | Seek backward / forward |
| `,` or `<` | Previous frame |
| `.` or `>` | Next frame |
| `F11` | Toggle full screen |
| `Escape` | Exit full screen |
| `Ctrl+O` | Open file |
| `Ctrl+0` | Reset zoom |
| `Ctrl+S` | Save current frame |
| `Ctrl+L` | Show / hide the playlist |
| `[` | Set / clear marker A |
| `]` | Set / clear marker B |
| `Delete` | Remove selected playlist items (in the playlist) |
| `Shift+Delete` | Remove selected items and delete the files from disk (asks for confirmation) |

Frame stepping (`,`/`.`) and markers (`[`/`]`) work on any keyboard layout — including Cyrillic ЙЦУКЕН — because they are bound to the physical key position, not the character.

## Built with

- [Python 3](https://python.org)
- [PyQt5](https://riverbankcomputing.com/software/pyqt/)
- [libmpv](https://mpv.io) via [python-mpv](https://github.com/jaseg/python-mpv)

## License

MIT © 2026 Igor Leshin
