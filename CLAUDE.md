# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the application

```
python main.py
# or
run.bat
```

Requires Python 3.8+ and `libmpv-2.dll` in the project's `lib/` folder (or `C:\Program Files\mpv`).
Download a libmpv dev build from https://sourceforge.net/projects/mpv-player-windows/files/libmpv/
and extract `libmpv-2.dll` into `lib/`.

## Building a standalone distribution

```
build.bat
# or
pyinstaller vidmd.spec --noconfirm
```

Output: `dist\vidmd\` — a self-contained folder with `vidmd.exe` and `_internal\`.
Zip and publish `dist\vidmd\` as a GitHub Release asset; no Python or pip required for end users.

## Releasing a new version

1. Bump `__version__` in `player/version.py` (e.g. `'0.2.0'`)
2. Commit and push
3. Run `release.bat`

`release.bat` reads the version from `player/version.py`, creates a git tag `v{version}`, and pushes it to origin.
GitHub Actions then builds the EXE, patches the build number into the version, and publishes a GitHub Release with a zip asset automatically.

## CI/CD (GitHub Actions)

Two workflows in `.github/workflows/`:

| Workflow | Trigger | What it does |
|---|---|---|
| `test.yml` | Every push / PR | Runs `pytest tests/ -v` on `windows-latest` |
| `build.yml` | Push to `main` or tag `v*.*.*` | Downloads `libmpv-2.dll` from the `libmpv-bundled` release, builds with PyInstaller, patches `__version__` with the run number, uploads artifact; creates a GitHub Release on tag push |

`libmpv-2.dll` is stored as an asset in the `libmpv-bundled` release on this repository (not committed to git). To update it, delete and recreate that release with a new DLL.

`vidmd.spec` bundles `lib\libmpv-2.dll` into `_internal\lib\` and adds
`player.locales.*` as hidden imports (they are loaded dynamically via `importlib`).

`main.py` detects the PyInstaller frozen environment via `sys.frozen` and uses
`sys._MEIPASS` (the `_internal\` folder) as the base directory for the DLL search,
instead of `os.path.dirname(__file__)` which would resolve incorrectly in that context.

## Installing dependencies

```
pip install -r requirements.txt
```

## Running tests

```
pip install -r requirements-test.txt
pytest tests/ -v
# with coverage:
pytest tests/ --cov=player --cov-report=term-missing
```

Tests cover only pure logic — no Qt/mpv instance required. All 47 tests complete in under a second.

| File | What it tests |
|---|---|
| `tests/test_fmt_ms.py` | `_fmt_ms()` time formatting including the no-leading-zero hour branch |
| `tests/test_i18n.py` | Translation lookup, key fallback, all three locales, unknown language handling |
| `tests/test_debug_log.py` | `_Logger` state machine: enable/disable, log format, bad path, re-enable |
| `tests/test_theme_resolve.py` | `resolve()` for explicit and auto themes; registry not called for explicit values |
| `tests/test_settings_parsing.py` | JSON parsing for speeds/intervals/thumbnail size with valid, null, and malformed inputs |

## Architecture

Vidmd is a Windows desktop video player built with PyQt5 + libmpv.

### Module overview

| File | Role |
|---|---|
| `main.py` | Entry point. Sets per-monitor DPI awareness and adds the `lib/` DLL directory to `os.add_dll_directory` **before** importing Qt or mpv. |
| `player/main_window.py` | Top-level window. Wires `VideoWidget`, `ControlBar`, `FrameSaver`, and `AppSettings` together via Qt signals. Handles drag & drop, status bar (filename / resolution / FPS), always-on-top toggle, keyboard shortcuts, theme application, frame walk timer, and loop/AB-marker logic. Menu bar: **File** (Open, Exit), **Tools** (Settings), **Help** (About). Corner widget has four buttons with an 8 px gap between the two groups: **Кадр** (save frame, `Ctrl+S`), a **log icon** button (`QStyle.SP_FileDialogDetailedView`, debug log toggle) — then **⛶** (full-screen toggle, `F11`) and **📌** (always-on-top pin). |
| `player/video_widget.py` | mpv render surface (`QOpenGLWidget`). Owns the `mpv.MPV` instance and `MpvRenderContext`. Implements zoom/pan via mpv's `video-zoom` / `video-pan-x` / `video-pan-y` properties. Seek and frame-step delegate directly to mpv commands. `open_file(path, demuxer_format=None)` accepts an optional lavf demuxer hint and always emits `playing` after loading to guarantee UI sync. `set_ab_loop(a_ms, b_ms)` / `clear_ab_loop()` set mpv's `ab_loop_a` / `ab_loop_b` properties for native AB-loop. |
| `player/control_bar.py` | Three button blocks + volume/speed controls. **Block 1** (transport): ⏪ seek-back, ▶/⏸ play-pause, ⏹ stop, ⏩ seek-fwd, ↺ loop toggle. **Block 2** (frame navigation): ⏮ prev-frame, ◀◀ auto-walk-bwd, interval combo, ▶▶ auto-walk-fwd, ⏭ next-frame. **Block 3** (markers): **A** / **B**. Right side: `Vol:` + volume slider + mute icon (`QStyle.SP_MediaVolume/SP_MediaVolumeMuted`), `Speed:` + speed combo. `seek_backward_clicked` / `seek_forward_clicked` signals connect in `MainWindow` to `video_widget.seek_backward/forward(step_ms)`. Play and pause are merged into a single `play_pause_clicked` signal; `set_playing_state(bool)` flips the button icon. Speed list is configurable via `initial_speeds` / `set_speeds()`. Frame interval list is configurable via `initial_frame_intervals` / `set_frame_intervals()`; `reset_frame_walk()` stops the walk visually without emitting signals. Loop/marker state is set via `set_loop_state(bool)`, `set_marker_a_state(bool)`, `set_marker_b_state(bool)`; marker positions on the progress bar are updated via `update_markers(a_ms, b_ms)`. All UI labels (`Frame:`, `Vol:`, `Speed:`) are wrapped in `tr()`. |
| `player/progress_bar.py` | `QSlider` subclass that distinguishes user-initiated seeks from programmatic position updates. Overrides `paintEvent` to draw A/B marker decorations: an amber strip between both markers when both are set, or a green tick (A) / red tick (B) when only one is set. `set_markers(a_ms, b_ms)` updates the decoration and triggers a repaint. Emits `hovered_ms(int)` while the mouse hovers without a button held (requires `setMouseTracking(True)`), and `hover_left()` on `leaveEvent`. |
| `player/frame_saver.py` | Captures the current frame via mpv's `screenshot-to-file` command. Supports PNG, JPEG, and WebP. |
| `player/thumbnail_worker.py` | Background thumbnail generator for the progress bar hover preview. Runs a hidden `mpv.MPV(vo='null', ao='null')` in a `QThread`. Slots `set_file` / `request_thumbnail` / `shutdown` are called via queued signals from the main thread. `request_thumbnail` fires immediately when the worker is idle (`QTimer.start(0)`) or coalesces rapid movements into a 30 ms debounce when busy (latest-wins). Seeks with `'keyframes'` mode for low latency; waits for the `playback-restart` event via `threading.Event`, then captures via `screenshot-raw 'video'`. Converts `bgr0` pixel data to `QImage` (Format_ARGB32 → RGB32) and emits `thumbnail_ready(ms, QImage)`. |
| `player/preview_popup.py` | Frameless hover-preview popup (`Qt.ToolTip \| FramelessWindowHint \| WA_ShowWithoutActivating \| WA_TransparentForMouseEvents`). Shows a scaled thumbnail `QLabel` and a timecode `QLabel`. `update_thumbnail(image, ms)` updates both; `show_at(global_x, bar_top_y, window_rect)` positions the popup centered on the cursor, clamped within the window; `hide_popup()` hides it. |
| `player/settings.py` | Thin wrapper around `QSettings` for volume, seek step, last directory, theme, speed list, frame interval list, and log path (all persisted as JSON). Also hosts `SettingsDialog` (speed editor + frame interval editor + log path picker, all with add / edit / remove / reset to defaults) and `_IntervalDialog` (fps-or-ms input with live preview). |
| `player/theme.py` | Dark / light / auto theme. Reads the Windows registry to detect the system setting; applies the Fusion style with a custom dark palette or the stock Fusion palette for light mode. |
| `player/debug_log.py` | Thread-safe on/off debug logger. Disabled by default; toggled from the Log button in the control bar. Appends to `vidmd_debug.log` next to `main.py` by default (configurable via Settings → «Файл лога»), with millisecond timestamps relative to the moment logging was turned on. |

### Critical threading constraint

mpv property-observer callbacks fire on **mpv internal threads**, not the Qt main thread. `_MpvBridge` (in `video_widget.py`) is a `QObject` whose observers only call `emit()` — never any mpv API or GL calls. `MainWindow._bind_signals()` connects those signals to Qt slots that do the actual work on the main thread. Violating this causes random crashes.

### Initialization order

1. DPI awareness (`ctypes.windll.shcore.SetProcessDpiAwareness`) — must precede `QApplication`.
2. `QApplication` with `AA_EnableHighDpiScaling`.
3. `MainWindow.__init__()` — creates `VideoWidget` (mpv instance), `ControlBar`, `FrameSaver`. Applies theme from saved settings.
4. `window.show()` — makes the native HWND valid.
5. `window.restore_window_flags()` — applies saved always-on-top state. `MpvRenderContext` is created lazily inside `VideoWidget.initializeGL()` when Qt first paints the `QOpenGLWidget`.

### Rendering

`VideoWidget` subclasses `QOpenGLWidget`. On first paint Qt calls `initializeGL()`, which creates `MpvRenderContext` with `vo=libmpv`. mpv's render thread calls `_ctx.update_cb` when a new frame is ready; that callback emits `_need_update` (a queued Qt signal) which triggers `QOpenGLWidget.update()` → `paintGL()`. `paintGL()` calls `ctx.render(flip_y=True, ...)` into the widget's default FBO. This keeps the widget a normal Qt widget — no WndProc hijack, so all mouse/keyboard events reach Qt directly.

### Seek / frame navigation

mpv handles all seek and frame-step operations natively, all via `command_async` so the Qt thread never blocks:

- `seek_forward(ms)` / `seek_backward(ms)` → `mpv.command_async('seek', ±s, 'relative', 'exact')`
- `seek_to_position(ms)` → `mpv.command_async('seek', s, 'absolute', 'exact')`
- `next_frame()` / `prev_frame()` → `_frame_step('frame-step' / 'frame-back-step')`

The complex coalescing queue and multi-stage `_goto_frame_paused` logic from the old VLC backend are gone — mpv's internal scheduler handles coalescing and backward seeks reliably.

Frame stepping: at most one step is outstanding at a time, tracked by `_step_in_flight` / `_step_started` / `_step_cmd` (last issued command). Further requests are dropped until it completes. Two watchdogs guard against a step that never completes:

- **2-second reactive watchdog** inside `_frame_step`: triggers only on the *next* button press; logs the wedged command and forces a new step.
- **500 ms periodic watchdog** (`_step_stuck_timer`, a `QTimer` ticking every 500 ms): calls `_check_step_stuck()` to log a STUCK-WATCH message even when the user has stopped pressing buttons — catches the frozen-state case the reactive watchdog misses.

`_on_step_done` runs on mpv's event thread and only does thread-safe work (logging + clearing the flag). All log messages use structured tags: `ISSUE`, `DROP`, `WATCHDOG`, `STUCK-WATCH`, `EXCEPTION`, `OK`, `UNEXPECTED`.

### Frame walk

The **frame walk** feature plays through the video frame-by-frame at a configurable rate without using mpv's normal playback speed. Two toggle buttons (◀◀ / ▶▶) in the control bar start/stop auto-walk in the respective direction; they are mutually exclusive. The interval combo box sets the step rate (e.g. "2 fps" = 500 ms between steps).

`MainWindow` drives frame walk with a `QTimer` (`_fw_timer`). Each timeout calls `video_widget.prev_frame()` or `next_frame()` depending on `_fw_direction`. `_stop_frame_walk()` stops the timer and calls `ControlBar.reset_frame_walk()` to uncheck both buttons visually. Frame walk is automatically stopped on: user seek, play/pause toggle (play), file load, stop, and end-of-file.

The interval list is persisted in `AppSettings.frame_intervals()` as JSON and editable via `SettingsDialog`. `_IntervalDialog` lets the user enter a value in fps or ms with a live ms-preview label.

### Loop / AB markers

The **↺ loop** button toggles continuous playback looping. It works in three modes:

- **Simple loop** (no markers set): when end-of-file is reached, `MainWindow._on_end_reached` seeks back to position 0 (or marker A if only A is set) and resumes playback.
- **AB loop** (both markers set): `VideoWidget.set_ab_loop(a_ms, b_ms)` delegates to mpv's native `ab_loop_a` / `ab_loop_b` properties, so mpv handles the loop boundary entirely without polling.
- **Loop + frame walk**: `_fw_step` checks loop boundaries manually (threshold `_FW_BOUNDARY_MS = 50 ms`). When the walk reaches the out-point it seeks to the in-point and sets `_fw_just_wrapped = True` to skip the next boundary check (avoids double-wrap on the tick immediately after the seek).

The **A** and **B** buttons (`[` / `]`) set or clear the respective marker at the current playback position. Clicking an already-set marker clears it. `_apply_loop_to_mpv()` is called whenever loop state or marker values change; it either activates the native AB loop or clears it. Markers and loop state are reset on Stop and on file load.

`ProgressBar.set_markers(a_ms, b_ms)` triggers a `paintEvent` repaint: if both markers are set, an amber strip spans the region between them; if only one is set, a 3-px green (A) or red (B) tick is drawn at its position.

### Zoom / pan

`VideoWidget` stores `_zoom` (linear, 1.0–8.0), `_pan_x`, `_pan_y` (fractions of window size, matching mpv's units). `_apply_view()` converts `_zoom` to `video-zoom = log2(_zoom)` and sets `video-pan-x` / `video-pan-y` directly on the mpv instance. `_clamp_pan()` limits pan so the picture can't be dragged fully off-screen. `Ctrl+0` resets zoom. Drag-to-pan is active when `_zoom > 1.0`.

### Media info (video size, FPS, duration, position, play state)

mpv property observers (`dwidth`, `dheight`, `container-fps`, `duration`, `time-pos`, `pause`, `idle-active`) fire on mpv threads and update cached fields (`_video_w`, `_video_h`, `_fps`, `_duration_ms`, `_position_ms`, `_paused`, `_idle`) directly. No polling or retry loops needed. `MainWindow` reads these via `VideoWidget.video_size()`, `VideoWidget.fps()`, `VideoWidget.duration_ms()`, `VideoWidget.position_ms()`, `VideoWidget.is_playing()`.

**Critical:** `position_ms()` and `is_playing()` must NEVER call `mpv_get_property` (i.e. read `self._mpv.time_pos`, `self._mpv.pause`, `self._mpv.idle_active`) from the Qt main thread. During an expensive `frame-back-step` (backward seek + re-decode, especially under zoom/hwdec), mpv core blocks waiting for `paintGL` on the Qt thread; if the Qt thread simultaneously blocks in `mpv_get_property`, neither side can proceed — the whole UI deadlocks. The `time-pos`, `pause`, and `idle-active` observers were added specifically to cache these values and eliminate all blocking reads from the hot path.

### Keyboard shortcuts

Most shortcuts are bound via `QShortcut` in `MainWindow._bind_shortcuts()`. Frame stepping (`,`/`.`) and markers (`[`/`]`) are **also** handled in `MainWindow.keyPressEvent` using `nativeScanCode()` (Windows Set-1 hardware scan codes), so they work regardless of the active keyboard layout. On a Cyrillic ЙЦУКЕН layout those physical keys produce `б`/`ю`/`х`/`ъ`, which a character-based `QShortcut` never matches — the `QShortcut` handles Latin layout; `keyPressEvent` handles everything else. No double-trigger: on Latin layout `QShortcut` consumes the event before `keyPressEvent` fires.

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
| `Ctrl+S` | Save current frame |
| `[` | Set / clear marker A |
| `]` | Set / clear marker B |

### Drag & drop file validation

`MainWindow.dropEvent` checks the dropped file against `_KNOWN_VIDEO_EXTS` (a frozenset of known extensions). If the extension is unknown, `_probe_video_content()` reads the first 16 bytes and checks for magic signatures (MP4/MOV `ftyp`, MKV `\x1a\x45\xdf\xa3`, AVI `RIFF…AVI `, MPEG-PS `\x00\x00\x01\xba`, FLV `FLV\x01`, WMV `\x30\x26\xb2\x75`). Files that fail both checks are rejected with a status-bar message. The optional `demuxer_format` string is forwarded to `VideoWidget.open_file()` for formats whose extension is ambiguous (e.g. `.m`/`.mp` → `mp4`).

### Always on top

Toggled by the 📌 button in the control bar. Implemented in `MainWindow._on_always_on_top_toggled` via `ctypes.windll.user32.SetWindowPos` with `HWND_TOPMOST` (`-1`) / `HWND_NOTOPMOST` (`-2`), `SWP_NOMOVE | SWP_NOSIZE` (`0x0003`).

### Progress bar hover preview

When the mouse moves over the progress bar without a button held, `ProgressBar` emits `hovered_ms(ms)`. `MainWindow` connects this to two slots: `_on_progress_hover` (sets `_thumb_hover_active = True`) and `ThumbnailWorker.request_thumbnail` (queued, cross-thread). When the mouse leaves, `hover_left` fires `_on_hover_left` which hides the popup and clears the flag.

`ThumbnailWorker` runs in a `QThread`. Its debounce `QTimer` (created in `_init_timer` after `QThread.started` to ensure correct thread affinity) either fires immediately (`start(0)`) when the worker is idle, or after a 30 ms window when busy. `_process_pending` seeks the hidden mpv instance to the target position (`'keyframes'` mode for speed), waits for `playback-restart` via `threading.Event`, then calls `screenshot-raw 'video'`. The raw `bgr0` frame is wrapped as `QImage.Format_ARGB32`, converted to `Format_RGB32` (fills A=0 → 0xFF), and scaled to the configured thumbnail size. `thumbnail_ready(ms, QImage)` is auto-delivered to the main thread via Qt's queued connection.

`MainWindow._on_thumbnail_ready` calls `PreviewPopup.update_thumbnail` then `show_at(cursor_x, bar_top_y, window_rect)`. The popup has `WA_TransparentForMouseEvents` so it never interferes with hover events.

Thumbnail size (160×90 / 240×135 / 320×180, default 240×135) is persisted in `AppSettings.thumbnail_size()` and editable via `SettingsDialog`. Changing the size re-calls `_notify_worker_file` which rebuilds the hidden mpv instance with the new dimensions.

`MainWindow.closeEvent` emits `_thumb_shutdown` (queued → `ThumbnailWorker.shutdown`) then calls `thread.quit()` / `thread.wait(3000)` to ensure clean teardown before the window is destroyed.

### Debug logging

The **Log** button in the control bar calls `debug_log.logger.set_enabled(on, path=custom)`, where `custom` comes from `AppSettings.log_path()`. The default log path is `vidmd_debug.log` next to `main.py` (not in the home directory). A custom path can be set in **Settings → Файл лога** via a text field with a «Обзор…» browse button. When enabled, seek, frame-step, and zoom operations are logged with millisecond timestamps. The log may be written from mpv callbacks (on internal threads), so `_Logger` uses a `threading.Lock`.
