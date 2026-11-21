# Vidmd

A lightweight Windows desktop video player built with **PyQt5** and **libmpv**.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)
![Version](https://img.shields.io/badge/version-0.1.3-orange)

## Features

- **Frame-by-frame navigation** — step forward/backward one frame at a time, or auto-walk at a configurable rate
- **AB-loop markers** — set A and B points; mpv handles the loop boundary natively
- **Zoom & pan** — 1×–8× zoom with drag-to-pan; resets with Ctrl+0. The **⊕ keep zoom** toggle preserves the zoom and pan across file loads (handy when going through a playlist of same-framed clips)
- **Progress-bar thumbnail preview** — hover over the seek bar to see a frame preview at that position
- **Frame export** — save the current frame as PNG, JPEG, or WebP (Ctrl+S)
- **Dark / light / auto theme** — follows the Windows system setting automatically
- **Drag & drop** — drop a video file onto the window; unknown extensions are validated by magic bytes
- **Playlist** — dockable queue with recursive folder scan, auto-advance, repeat (off / all / one) and shuffle; save / load as `*.vidmd.json` (Ctrl+L to show)
- **Motion detector mode** — scan the playlist for clips with no motion (highlighted in amber), see where motion starts in the others, and jump straight to it
- **Protected files (`.vmde`)** — encrypt videos with a PIN (AES-256) so other players can't open them; Vidmd plays them directly with full seeking and frame stepping, decrypting in memory only (see [Protected files](#protected-files))
- **Media info** — the status bar shows container · codec · resolution · FPS; hover it for details (bit depth, HDR, bitrate, audio, file size, dropped frames)
- **Pause on minimize** — minimizing pauses playback; restoring resumes only if it was playing before
- **Configurable seek step, playback speed, and frame interval**
- **Debug log** — toggleable structured log with millisecond timestamps
- **i18n** — UI available in English, Russian, and Ukrainian

## Download

Grab the latest pre-built zip from [Releases](https://github.com/IgorLeshin/Vidmd/releases), unzip, run `vidmd.exe`. No Python or pip required.

## Requirements

- Windows 10/11
- Python 3.8+
- `libmpv-2.dll` — download a dev build from [sourceforge.net/projects/mpv-player-windows/files/libmpv](https://sourceforge.net/projects/mpv-player-windows/files/libmpv/) and place it in the project's `lib/` folder

## Installation

```bash
git clone https://github.com/IgorLeshin/Vidmd.git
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

## Protected files

**Tools → Protect files (encrypt)…** (or the 🔒 button on the playlist toolbar) converts the selected playlist items — or the whole queue — into `.vmde` files that only Vidmd can play. **Unprotect files (decrypt)…** restores the originals.

- A new file is written next to each source (`video.mp4` → `video.vmde`) and checked after writing; the originals are left untouched — delete them yourself once you're satisfied.
- The first time you encrypt, you choose a PIN for your collection. Vidmd asks for it once per session when you open a protected file.
- **The PIN cannot be recovered.** It isn't stored anywhere, so if you forget it the protected files can't be opened. Keep the originals or remember the PIN.
- This keeps casual users and other players from opening the files. It is not DRM.

## Built with

- [Python 3](https://python.org)
- [PyQt5](https://riverbankcomputing.com/software/pyqt/)
- [libmpv](https://mpv.io) via [python-mpv](https://github.com/jaseg/python-mpv)
- [cryptography](https://cryptography.io) for protected files

## License

Copyright © 2026 Igor Leshin

Vidmd is free software, licensed under the [GNU General Public License v3.0](LICENSE)
(or, at your option, any later version).

The pre-built release bundles third-party components under their own licenses:
[PyQt5](https://riverbankcomputing.com/software/pyqt/) (GPL v3),
[libmpv](https://github.com/mpv-player/mpv) (GPL v2+ in the bundled build; source at
https://github.com/mpv-player/mpv),
[python-mpv](https://github.com/jaseg/python-mpv) (GPL v2+ / LGPL v2.1+),
[cryptography](https://github.com/pyca/cryptography) (Apache 2.0 / BSD).
