# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the application

```
python main.py
# or
run.bat
```

Requires Python 3.8+ and VLC installed at `C:\Program Files\VideoLAN\VLC`.

## Installing dependencies

```
pip install -r requirements.txt
```

## Architecture

Vidmd is a Windows desktop video player built with PyQt5 + libVLC.

### Module overview

| File | Role |
|---|---|
| `main.py` | Entry point. Sets per-monitor DPI awareness and adds VLC DLL directory **before** importing Qt or VLC. |
| `player/main_window.py` | Top-level window. Wires `VideoWidget`, `ControlBar`, `FrameSaver`, and `AppSettings` together via Qt signals. Handles drag & drop, status bar (filename / resolution / FPS), always-on-top toggle, keyboard shortcuts, and theme application. |
| `player/video_widget.py` | VLC render surface. Owns the `vlc.Instance` and `vlc.MediaPlayer`. Implements zoom/pan via `video_set_crop_geometry` and frame-accurate seek/step via a coalescing request queue. |
| `player/control_bar.py` | Transport buttons, progress bar, volume slider, speed combo, Log toggle, Always-on-top pin. Emits pure signals; has no reference to the player. |
| `player/progress_bar.py` | `QSlider` subclass that distinguishes user-initiated seeks from programmatic position updates. |
| `player/frame_saver.py` | Captures the current frame. VLC writes a temp PNG; Qt then re-encodes it to the user's chosen format. |
| `player/settings.py` | Thin wrapper around `QSettings` for volume, seek step, last directory, and theme. Also hosts `SettingsDialog`. |
| `player/theme.py` | Dark / light / auto theme. Reads the Windows registry to detect the system setting; applies the Fusion style with a custom dark palette or the stock Fusion palette for light mode. |
| `player/debug_log.py` | Thread-safe on/off debug logger. Disabled by default; toggled from the Log button in the control bar. Appends to `~/vidmd_debug.log` with millisecond timestamps relative to the moment logging was turned on. |

### Critical threading constraint

VLC event callbacks fire on **VLC internal threads**, not the Qt main thread. `_VLCBridge` (in `video_widget.py`) is a `QObject` whose lambdas only call `emit()` — never any VLC API. `MainWindow._bind_signals()` then connects those signals to Qt slots that do the actual work on the main thread. Violating this causes random crashes.

### Initialization order

1. DPI awareness (`ctypes.windll.shcore.SetProcessDpiAwareness`) — must precede `QApplication`.
2. `QApplication` with `AA_EnableHighDpiScaling`.
3. `MainWindow.__init__()` — creates `VideoWidget` (VLC instance), `ControlBar`, `FrameSaver`. Applies theme from saved settings.
4. `window.show()` — makes the native HWND valid.
5. `window.video_widget.attach_vlc()` — calls `set_hwnd(winId())`. Must be after `show()`.

### Frame-accurate seek / navigation

`VideoWidget` serialises all seek and frame-step requests through a single coalescing queue:

- `_pending_seek_delta` (ms, from arrow-key seeks), `_pending_seek_abs` (ms, from progress-bar drag), and `_pending_steps` (frames) accumulate and are merged into one target on the next drain.
- `_op_timer` drains the queue after `OP_COOLDOWN_MS` (130 ms). While an operation is in flight, `_busy = True` prevents a second one from starting.
- **During playback** — `set_time()` is called directly; VLC's clock is reliable.
- **While paused** — `_goto_frame_paused()` handles the multi-stage process:
  - *Forward* step: calls native `next_frame()` repeatedly (`DECODE_STEP_MS = 22 ms` apart). This is the only reliable primitive for inter-frame precision.
  - *Backward / jump*: `set_time()` to one frame before the target (lands on a keyframe), waits `SEEK_SETTLE_MS = 140 ms`, reads the landed keyframe with `get_time()`, then decodes forward with `next_frame()` to reach the target. Up to 4 retries if the clock hasn't settled.
- `_cur_frame` (integer frame index) is the authoritative position while paused — `get_time()` cannot be trusted after pausing or seeking. It is re-synced from `get_time()` only during live playback.
- `MAX_DECODE_FRAMES = 600` caps a single forward-decode span.

### Zoom / pan

`VideoWidget` stores `_zoom`, `_pan_x`, `_pan_y` and translates them into a VLC crop geometry string (`"WxH+X+Y"`). On paused video, VLC won't repaint until it advances a frame, so `_apply_crop` schedules `next_frame()` via `QTimer.singleShot(30, ...)` when paused. `Ctrl+0` resets zoom. Drag-to-pan is active when `_zoom > 1.0`.

### Video size caching

`vlc.MediaPlayer.video_get_size()` returns `(0, 0)` until VLC renders the first frame. `VideoWidget` schedules four retries (150 ms, 400 ms, 800 ms, 1500 ms) via `_schedule_cache_size()` on `playing` and `length_changed` events.

### Keyboard shortcuts

Bound in `MainWindow._bind_shortcuts()` via `QShortcut` so they work even when the video surface is focused.

| Key | Action |
|---|---|
| `Space` | Play / pause toggle |
| `Left` / `Right` | Seek backward / forward by the configured step (default 5 s) |
| `,` or `<` | Previous frame |
| `.` or `>` | Next frame |
| `F11` | Toggle full screen |
| `Escape` | Exit full screen |
| `Ctrl+O` | Open file dialog |
| `Ctrl+0` | Reset zoom |

### Always on top

Toggled by the 📌 button in the control bar. Implemented in `MainWindow._on_always_on_top_toggled` via `ctypes.windll.user32.SetWindowPos` with `HWND_TOPMOST` (`-1`) / `HWND_NOTOPMOST` (`-2`), `SWP_NOMOVE | SWP_NOSIZE` (`0x0003`).

### Debug logging

The **Log** button in the control bar calls `debug_log.logger.set_enabled(on)`. When enabled, all seek/frame-step operations are logged to `~/vidmd_debug.log` with millisecond timestamps. The log is also written from VLC callbacks (on internal threads), so `_Logger` uses a `threading.Lock`. VLC's own C-level warnings are suppressed at file-descriptor level in `VideoWidget.__init__` (stderr redirected to devnull during `vlc.Instance()` construction).
