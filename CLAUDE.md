# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Planned (not yet implemented) work is tracked in `TODO.md`; larger items have a write-up in `docs/todo/`. This file describes only what exists today.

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
| `build.yml` | Push to `main` or tag `v*.*.*` | Downloads `libmpv-2.dll` from the `libmpv-bundled` release, builds with PyInstaller, patches `__version__` with the run number, copies `LICENSE` (GPL-3.0) into the zip as `LICENSE.txt`, uploads artifact; creates a GitHub Release on tag push |

`libmpv-2.dll` is stored as an asset in the `libmpv-bundled` release on this repository (not committed to git). To update it, delete and recreate that release with a new DLL.

`vidmd.spec` bundles `lib\libmpv-2.dll` into `_internal\lib\` and adds
`player.locales.*` as hidden imports (they are loaded dynamically via `importlib`).
`cryptography` (protected `.vmde` files) needs nothing in the spec — PyInstaller's
bundled `hook-cryptography` collects it, including `cryptography\hazmat\bindings\_rust.pyd`
(OpenSSL is statically linked into it).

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

Tests cover only pure logic — no Qt/mpv instance required. All 294 tests complete in under a second.

| File | What it tests |
|---|---|
| `tests/test_fmt_ms.py` | `_fmt_ms()` time formatting including the no-leading-zero hour branch |
| `tests/test_i18n.py` | Translation lookup, key fallback, all three locales, unknown language handling; motion-detection keys present + translated in `ru`/`uk` |
| `tests/test_debug_log.py` | `_Logger` state machine: enable/disable, log format, bad path, re-enable |
| `tests/test_theme_resolve.py` | `resolve()` for explicit and auto themes; registry not called for explicit values |
| `tests/test_settings_parsing.py` | JSON parsing for speeds/intervals/thumbnail size with valid, null, and malformed inputs; playlist `repeat`/`shuffle` and `window_state`/`window_geometry` round-trips; `motion_sensitivity` / `motion_sample_value` / `motion_sample_unit` defaults, validation, round-trips |
| `tests/test_media_scan.py` | `is_video_file()` extension matching, `probe_video_content()` magic bytes, `natural_key()` ordering, `scan_folder()` recursion / sort / limit |
| `tests/test_playlist_model.py` | `PlaylistModel` add/dedup, `next_index`/`prev_index` for every `RepeatMode`, shuffle-lap coverage, remove/move current reindexing; `PlaylistEntry.motion` tri-state defaults, `mark_motion`/`clear_motion`, flag survives `reorder`/`remove`; `PlaylistEntry.motion_ms` defaults / set by `mark_motion` / reset by `clear_motion` / survives `reorder`/`remove`, `current_motion_ms()` |
| `tests/test_playlist_io.py` | `to_json()` relative/absolute path selection per drive, `from_json()` relative/absolute resolution, basename fallback, best-guess on unresolved, `repeat`/`shuffle` round-trip, bad-document rejection, `looks_like_playlist()` |
| `tests/test_minimize_pause.py` | `MinimizePause` pause-on-minimize bookkeeping: resume only what the minimize interrupted, frame-walk suspend/resume, duplicate events, `reset()` |
| `tests/test_motion_detector.py` | Pure motion-detection logic: `sensitivity_to_threshold()` curve + clamping, `rgb_luma()`, `downsample_gray()` (stride padding, nearest-neighbour), `frame_diff_score()` MAD, `frames_to_seconds()` / `resolve_interval_seconds()`, `build_sample_positions()` (first + last always, dedup, `max_samples` thinning), `decide_motion()` early-exit, `analyze_gray_frames()`, `MotionConfig` frozen/defaults |
| `tests/test_vmde.py` | Protected `.vmde` format: header pack/parse + rejection, encrypt → `VmdeReader` random-access reads match plaintext, EOF/seek clamping, wrong PIN, decrypt round-trip restores the original extension, `name (1).ext` naming, cancel removes partial output, never overwrites an existing file, `KeyRing` multi-PIN, recognition by magic regardless of extension |
| `tests/test_media_info.py` | Status-bar media info: `container_label()` (lavf comma lists, extension pick, mp4 preference for `.vmde`/`.m4v`, WebM), `codec_label()`, `bit_depth()`, `dynamic_range()`, size/bitrate/duration formatters, `video_bitrate()` container value vs. file-average fallback, `status_parts()`, `tooltip_rows()` (optional rows only when relevant), ru/uk keys present |
| `tests/test_vmde_worker.py` | `VmdeWorker.run` driven synchronously (no thread / QApplication): encrypt → verify → decrypt round-trip with `name (1).ext` results, originals kept, skip wrong-kind files, unknown PIN → `locked` with no output, cancel → `cancelled` + no partial files, one failing file doesn't abort the run; `PlaylistModel.insert_after` / `protected`; `AppSettings.vmde_salt` / `vmde_key_check` hex parsing |

## Architecture

Vidmd is a Windows desktop video player built with PyQt5 + libmpv.

### Module overview

| File | Role |
|---|---|
| `main.py` | Entry point. Sets per-monitor DPI awareness and adds the `lib/` DLL directory to `os.add_dll_directory` **before** importing Qt or mpv. |
| `player/main_window.py` | Top-level window. Wires `VideoWidget`, `ControlBar`, `FrameSaver`, `PlaylistController`, and `AppSettings` together via Qt signals. Handles drag & drop, status bar (filename / resolution / FPS), always-on-top toggle, keyboard shortcuts, theme application, frame walk timer, and loop/AB-marker logic. `_load_path(path, demuxer_format=None, start_ms=None)` is the shared load sequence (file dialog, drop-replace, and playlist all call it) — it first calls `vmde_ui.ensure_unlocked()` (PIN prompt for protected files) and aborts with a status-bar message if that fails; `_play_from_playlist(path, start_ms)` passes the entry's detected-motion position through as `start_ms`. Menu bar: **File** (Open, Open/Save Playlist, Exit), **Tools** (Settings, Protect files (encrypt)…, Unprotect files (decrypt)… — `_run_playlist_crypto(protect)` shows the dock and calls `PlaylistController.protect_files` / `unprotect_files`), **View** (Playlist `Ctrl+L`, Motion detector mode — checkable), **Help** (About). `_set_motion_mode(on)` toggles the motion-detector UI mode (see **Motion-detection utility**). Corner widget (`setCornerWidget` on the menu bar): **Frame** (`tr('Frame')`, save frame, `Ctrl+S`), a **log icon** button — 8 px gap — a **▤** playlist toggle, **🎥** motion-detector-mode toggle — 8 px gap — **⊕** keep-zoom toggle (own one-button group) — 8 px gap — then **⛶** (full-screen toggle, `F11`) and **📌** (always-on-top pin). The 🎥 button and the View menu action are kept in sync with `blockSignals`. |
| `player/playlist_panel.py` | `PlaylistDock(QDockWidget)` — the playlist UI (queue `QListWidget` with internal drag-reorder + external file/folder drops). Two `FlowLayout` toolbars, one above the list — `[Add files (SP_FileIcon), Add folder (SP_DirIcon)]` `[▼ down, ▲ up]` `addStretch()` `[Remove (SP_TrashIcon), Clear (SP_DialogResetButton)]` — and one below — `[prev/next (SP_MediaSkip*)]` `addStretch()` `[🔁/🔂 repeat-cycle, 🔀 shuffle]`. Buttons are packed into 2-button **group widgets** so a toolbar only ever wraps whole groups; `addStretch()` right-aligns the trailing group. A **🔍** analyze-motion button sits in its own group on the top toolbar, just left of the remove/clear group, and emits `analyze_motion_requested` — the group is **visible only in motion-detector mode** (`set_motion_mode(on)`, which also removes `DockWidgetClosable` while on). A **🔒** button in its own group (right of the 🔍 group, always visible) pops up a menu → `protect_requested` / `unprotect_requested`. Between the top toolbar and the list sits a hidden **inline scan-progress row** (`QProgressBar` + `SP_DialogCancelButton` → `scan_cancel_requested`) driven by `show_scan_progress(total, text=None)` / `set_scan_progress_text(text)` / `update_scan_progress(done, total)` / `hide_scan_progress()` — shared by the motion scan and encrypt/decrypt runs. `set_scanning(active)` disables add files / add folder / clear / ▲▼ / 🔍 / 🔒 and internal drag-reorder during a scan — playing, selecting and removing rows stay available. Every button has a tooltip and is `setFixedSize(32, <text-button height>)` to match the control-bar buttons (icon-only buttons render taller otherwise). Dock min width ≈ 80 px (a single group). Left & right dock areas; floatable and closable. Emits intent signals (`play_requested`, `external_paths_dropped`, `reordered`, `repeat_mode_changed`, `remove_requested(list, bool)`, `analyze_motion_requested`, `scan_cancel_requested`, …) consumed by `PlaylistController`. In motion-detector mode only, `set_entries()` renders a `motion is False` entry in amber (`QColor(200,140,0)`) with a `(no motion)` suffix, and a `motion is True` entry in green (`QColor(70,160,70)`) with a `(motion at MM:SS)` suffix (from `motion_ms`) — `missing` grey always wins. Protected entries (`entry.protected`) get a `🔒 ` prefix and, unless a motion colour applies, blue text (`QColor(60,130,220)`). External drops are emitted via `QTimer.singleShot(0, …)` (after the drag & drop finishes — see **Drag & drop**). `selected_paths()` returns the selected rows' paths (used to scope a motion scan to a selection). The queue list handles the `Delete` key (`Shift+Delete` = also erase files from disk); see the **Remove selected / delete from disk** bullet below. Inherits the app palette automatically. |
| `player/flow_layout.py` | `FlowLayout` — Qt's classic left-to-right-with-wrap layout (PyQt5 port) plus `addStretch()`: items added after it are right-aligned **only on the row the stretch marker landed on**; if they wrap to a later row they flow left like everything else. Used by the playlist toolbars. |
| `player/playlist_model.py` | `PlaylistModel` — pure Python, no Qt. Tracks the queue (`PlaylistEntry(path, missing, motion, motion_ms, protected)` — `protected` is `None` until the controller checks the file's `.vmde` magic; `motion` is tri-state `None`/`True`/`False` = not-analyzed / has-motion / no-motion; `motion_ms` is the position where motion starts, or `None`), current index, `RepeatMode` (`OFF`/`ALL`/`ONE`), and shuffle order. `add_paths()` dedups by normalized path; `next_index()`/`prev_index()` answer "what plays next" honoring repeat + shuffle (each shuffle lap visits every item once, reshuffles on wrap); `remove()`/`move()`/`reorder()` keep `current` pointed at the same entry (and carry `motion` / `motion_ms` with the entry). `mark_motion(index, value, motion_ms=None)` / `clear_motion()` mirror `mark_missing`; `current_motion_ms()` returns the current entry's `motion_ms`. `insert_after(anchor_path, path, protected=)` inserts right after the anchor's entry (appends if it's gone, `None` if already queued) keeping `current`; `mark_protected(index, value)`. |
| `player/playlist_io.py` | Pure logic, no Qt. Serializes / parses the queue as a JSON playlist file (`*.vidmd.json`). `to_json(paths, playlist_path, repeat=, shuffle=)` writes one item per path, relative to the playlist file's folder when on the same drive, absolute otherwise (forward slashes always); the doc carries a `vidmd_playlist` schema-version marker plus `repeat` / `shuffle`. `from_json(text, playlist_path, exists=)` resolves each entry (absolute as-is → relative to playlist dir → basename in playlist dir → best-guess) and raises `ValueError` on bad JSON / missing marker. `looks_like_playlist(path)` is an extension-only check for the drop handler. |
| `player/playlist_controller.py` | `PlaylistController(QObject)` — the only object `MainWindow` talks to for playlist. Owns the `PlaylistModel` and the `PlaylistDock`, bridges panel ↔ model, emits `play_path(str, object)` (path, `motion_ms` or `None`) → `MainWindow._play_from_playlist`, plus `current_motion_updated(object)` (a scan just analyzed the playing entry) and `scanning_changed(bool)`. `enqueue(paths, play_first=)` splits files vs folders; folders are scanned on a `_ScanWorker` `QThread` (same idiom as `ThumbnailWorker`). `advance()`/`go_prev()` skip missing files (bounded guard) and mark them in the list. `has_active_next()` lets `MainWindow._on_end_reached` decide whether to auto-advance. Also owns a **second** `QThread` running a `MotionScanWorker` (`player/motion_worker.py`); `analyze_motion()` gathers the non-missing playlist paths (or just the dock's current selection), reads the `motion_*` settings into a `MotionConfig`, freezes the dock (`set_scanning(True)`), shows the dock's inline progress row, and drives per-file results into `mark_motion()` + `_refresh()`. `_on_cancel_scan()` calls `worker.cancel()` **synchronously** on the GUI thread (a queued cross-thread signal would sit undelivered behind the blocking `analyze()` loop). `_remove()` calls `worker.skip(path)` for each removed row so a running scan drops it. `set_motion_mode(on)` forwards to the dock and refreshes. A **third** `QThread` runs the `VmdeWorker` (`player/vmde_worker.py`) for `protect_files()` / `unprotect_files()` (see **Protected files**); `is_busy()` = motion scan or crypto run active (they are mutually exclusive), and `_on_cancel_scan()` routes Cancel to whichever is running. `_refresh()` first runs `_fill_protected()` (reads the magic of entries not checked yet, once). `shutdown()` cancels and joins **all three** worker threads from `closeEvent`. |
| `player/media_scan.py` | Pure video-file helpers shared by the drop handler and the playlist scanner: `KNOWN_VIDEO_EXTS` (includes `.vmde`), `is_video_file()` (extension), `probe_video_content()` (MIME + magic-byte sniff, incl. the `VIDMDENC` magic of protected files), `natural_key()` / `scan_folder(root, limit=5000)` (recursive `os.walk`, video files only, naturally sorted). Moved here out of `main_window.py`. |
| `player/video_widget.py` | mpv render surface (`QOpenGLWidget`). Owns the `mpv.MPV` instance and `MpvRenderContext`. Implements zoom/pan via mpv's `video-zoom` / `video-pan-x` / `video-pan-y` properties. Seek and frame-step delegate directly to mpv commands. `open_file(path, demuxer_format=None, start_ms=None)` accepts an optional lavf demuxer hint and a start position (passed to mpv as the `start=` loadfile option), and always emits `playing` after loading to guarantee UI sync. `set_ab_loop(a_ms, b_ms)` / `clear_ab_loop()` set mpv's `ab_loop_a` / `ab_loop_b` properties for native AB-loop. |
| `player/control_bar.py` | Three button blocks + volume/speed controls. **Block 1** (transport): ⏪ seek-back, ▶/⏸ play-pause, ⏹ stop, ⏩ seek-fwd, ↺ loop toggle. **Block 2** (frame navigation): ⏮ prev-frame, ◀◀ auto-walk-bwd, interval combo, ▶▶ auto-walk-fwd, ⏭ next-frame. **Block 3** (markers): **A** / **B**, then **🎯** jump-to-motion (`jump_to_motion_clicked`; hidden unless motion-detector mode is on — `set_jump_to_motion_visible()` — and enabled only when the current file has a detected-motion position — `set_jump_to_motion_enabled()`). Right side: `Vol:` + volume slider + mute icon (`QStyle.SP_MediaVolume/SP_MediaVolumeMuted`), `Speed:` + speed combo. `seek_backward_clicked` / `seek_forward_clicked` signals connect in `MainWindow` to `video_widget.seek_backward/forward(step_ms)`. Play and pause are merged into a single `play_pause_clicked` signal; `set_playing_state(bool)` flips the button icon. Speed list is configurable via `initial_speeds` / `set_speeds()`. Frame interval list is configurable via `initial_frame_intervals` / `set_frame_intervals()`; `reset_frame_walk()` stops the walk visually without emitting signals. Loop/marker state is set via `set_loop_state(bool)`, `set_marker_a_state(bool)`, `set_marker_b_state(bool)`; marker positions on the progress bar are updated via `update_markers(a_ms, b_ms)`. All UI labels (`Frame:`, `Vol:`, `Speed:`) are wrapped in `tr()`. |
| `player/progress_bar.py` | `QSlider` subclass that distinguishes user-initiated seeks from programmatic position updates. Overrides `paintEvent` to draw A/B marker decorations: an amber strip between both markers when both are set, or a green tick (A) / red tick (B) when only one is set. `set_markers(a_ms, b_ms)` updates the decoration and triggers a repaint. Emits `hovered_ms(int)` while the mouse hovers without a button held (requires `setMouseTracking(True)`), and `hover_left()` on `leaveEvent`. |
| `player/frame_saver.py` | Captures the current frame via mpv's `screenshot-to-file` command. Supports PNG, JPEG, and WebP. |
| `player/thumbnail_worker.py` | Background thumbnail generator for the progress bar hover preview. Runs a hidden `mpv.MPV(vo='null', ao='null')` in a `QThread`. Slots `set_file` / `request_thumbnail` / `shutdown` are called via queued signals from the main thread. `request_thumbnail` fires immediately when the worker is idle (`QTimer.start(0)`) or coalesces rapid movements into a 30 ms debounce when busy (latest-wins). Seeks with `'keyframes'` mode for low latency; waits for the `playback-restart` event via `threading.Event`, then captures via `screenshot-raw 'video'`. Converts `bgr0` pixel data to `QImage` (Format_ARGB32 → RGB32) and emits `thumbnail_ready(ms, QImage)`. |
| `player/motion_detector.py` | **Pure** motion-detection logic (no Qt/mpv, unit-tested — same split as `media_scan` vs `thumbnail_worker`). `sensitivity_to_threshold()` maps 1–100 → a per-pixel MAD threshold (log curve `THRESH_MAX`=20 … `THRESH_MIN`=0.4). `downsample_gray()` nearest-neighbour-shrinks a raw `bgr0` screenshot to a packed 64×36 grayscale buffer; `frame_diff_score()` is the mean absolute difference of two such buffers. `build_sample_positions(duration, interval, max_samples=240)` returns the second-offsets to sample — **always** starts at `0.0` and **always** ends at `duration − 0.05` (last frame), dedups, thins the interior if over the cap. `resolve_interval_seconds()` converts the `seconds`/`frames` unit to seconds. `MotionConfig` (frozen) / `MotionResult`. |
| `player/motion_worker.py` | `MotionScanWorker(QObject)` — hidden `mpv.MPV(vo='null', ao='null')` on a `QThread`, mirroring `ThumbnailWorker`. Slot `analyze(paths, MotionConfig)` walks the list; per file: `m.play()`, wait for `duration`/`container-fps` + first `playback-restart` (`threading.Event`), sample each position via `screenshot-raw 'video'` → `downsample_gray`, compare consecutive frames, **early-exit** `True` on the first pair over threshold — with the motion timestamp = the landed position of the *last static sample* before the exceedance, so playback starts just before the motion — else `False` (or `None` if < 2 frames decoded / file failed to load / cancelled / skipped). First frame = no seek; interior = fast `'keyframes'` seek, **escalated to `'exact'`** when `time-pos` shows the seek didn't advance (sparse-keyframe files); last frame = `'exact'` seek. Signals `file_analyzed(path, bool|None, motion_ts_s|None)` / `progress(done, total)` / `finished` / `error(path, msg)`; `cancel()` sets a `threading.Event`; `skip(path)` adds to a lock-guarded skip-set checked before each file and before each sample. Both are plain thread-safe methods meant to be called directly, not via queued signals. Per-file `try/except` never aborts the run. |
| `player/media_info.py` | **Pure** formatting of the status-bar video info (no Qt/mpv). `status_parts()` → `MP4 · H.264 · 1920×1080 · 29.970 FPS`; `tooltip_rows()` → `(label, value)` rows for the hover tooltip: codec + profile, bit depth (from `pixelformat`), SDR/HDR10/HLG (from `gamma`), anamorphic PAR / rotation (only if non-trivial), bitrate, audio (codec, channels, sample rate), track counts (only if > 1 audio or any subs), duration, file size, dropped frames, 🔒 for `.vmde`. `container_label()` turns lavf's `mov,mp4,m4a,…` into one name using the file extension. Bitrate = the video track's `demux-bitrate` from the container, else the file average `size × 8 / duration`. |
| `player/minimize_pause.py` | `MinimizePause` — pure (no Qt) bookkeeping for pause-on-minimize. `MainWindow.changeEvent` (`QEvent.WindowStateChange`) calls `on_minimized(is_playing, is_walking)` → pauses mpv and stops `_fw_timer` (◀◀/▶▶ stay checked); `on_restored(is_playing)` → resumes only what the minimize interrupted — a video the user had paused themselves stays paused. |
| `player/preview_popup.py` | Frameless hover-preview popup (`Qt.ToolTip \| FramelessWindowHint \| WA_ShowWithoutActivating \| WA_TransparentForMouseEvents`). Shows a scaled thumbnail `QLabel` and a timecode `QLabel`. `update_thumbnail(image, ms)` updates both; `show_at(global_x, bar_top_y, window_rect)` positions the popup centered on the cursor, clamped within the window; `hide_popup()` hides it. |
| `player/settings.py` | Thin wrapper around `QSettings` for volume, seek step, last directory, theme, UI language, always-on-top, thumbnail size, speed list, frame interval list, log path, the motion-detection params (`motion_sensitivity` 1–100, `motion_sample_value` float, `motion_sample_unit` `'seconds'`/`'frames'` — all validated with a fallback to `DEFAULT_MOTION_*`), and the window / playlist-dock chrome (`window_geometry` = `saveGeometry()` blob, `window_state` = `QMainWindow.saveState()` blob, `playlist_repeat`, `playlist_shuffle` — the queue contents are **not** persisted), plus the protected-files collection `vmde_salt` / `vmde_key_check` (16 bytes each, stored as hex; `None` when absent/malformed — the PIN itself is never stored). Also hosts `SettingsDialog` — tabs **Playback** / **Motion detection** (`_build_motion_tab`: sensitivity spin, sample-every spin, unit combo) / **Interface** / **Advanced**, with the speed editor + frame interval editor + log path picker (add / edit / remove / reset to defaults) — and `_IntervalDialog` (fps-or-ms input with live preview). All writes happen in `_save_and_accept`. |
| `player/theme.py` | Dark / light / auto theme. Reads the Windows registry to detect the system setting; applies the Fusion style with a custom dark palette or the stock Fusion palette for light mode. |
| `player/debug_log.py` | Thread-safe on/off debug logger. Disabled by default; toggled from the log-icon button in the menu-bar corner widget. Appends to `vidmd_debug.log` next to `main.py` by default (configurable via Settings → Advanced → **Log file**), with millisecond timestamps relative to the moment logging was turned on. |
| `player/vmde.py` | **Pure** protected-video format (no Qt/mpv; needs `cryptography`). A `.vmde` file = 4 KiB header (`VIDMDENC` magic, PBKDF2-SHA256 salt/iterations, IV, key-check HMAC, original size + extension) + the original file AES-256-CTR-encrypted byte-for-byte. `VmdeReader` decrypts at any offset in O(1) (CTR) — `size`/`read`/`seek`/`close`. `KeyRing` (module singleton `keyring`) holds the session's PINs and caches derived keys per salt. `encrypt_file` / `decrypt_file` write a new file (`open(..., 'xb')`, never overwrite; partial output removed on error/cancel); `encrypted_name` / `decrypted_name` / `unique_path` give `name (1).ext` on collision. Dev CLI: `python -m player.vmde encrypt\|decrypt <files> --pin 1234`. |
| `player/vmde_stream.py` | `vidmd://` mpv stream protocol. `register(m)` is called on **every** `mpv.MPV` instance (`VideoWidget`, `ThumbnailWorker`, `MotionScanWorker`); `mpv_path(path)` returns `vidmd://<path>` for files with the `.vmde` magic (any extension), else `path`. Registers via `mpv._mpv_stream_cb_add_ro` directly — python-mpv's `register_stream_protocol` copies the buffer byte-by-byte in Python; here one `ctypes.memmove`. Callbacks run on mpv threads and only do file I/O + AES (no mpv/Qt calls). Wrong/no PIN → `MPV_ERROR_LOADING_FAILED`. **Reads are capped at `_MAX_READ` = 64 KiB**: mpv asks for 16+ MiB per read, and on a badly interleaved MP4 (audio/video chunks tens of MiB apart) the demuxer hops between regions hundreds of times per seek — filling full requests decrypted GBs per seek (seconds of lag on seek / frame-back-step / thumbnails). Short reads are legal; 64 KiB measured equal to plain-file speed. Diagnostics in the debug log: `vmde SLOW read` (> 50 ms) and a per-stream `vmde close` summary (reads, MB, seeks, max read). |
| `player/vmde_ui.py` | PIN prompts. `_ask_pin()` (password `QInputDialog`) and `_NewPinDialog` grab keyboard focus once shown via `_focus_when_shown` → `_force_foreground` (`AttachThreadInput` + `SetForegroundWindow`; otherwise a dialog opened while another app owns the foreground — e.g. Explorer after a drop — appears without keyboard focus). `ensure_unlocked(parent, path)` must run on the GUI thread **before** `loadfile` (mpv opens streams on its own threads where no dialog can be shown) — called from `MainWindow._load_path`; `unlock_many()` from `PlaylistController.analyze_motion` / `unprotect_files`. Wrong PIN re-prompts; cancel → `False`. `collection_job(parent, settings)` returns the `CryptoJob` for encryption: first time on this machine `_NewPinDialog` (PIN + repeat + "can't be recovered" warning) and stores the collection salt + key check in `AppSettings`; afterwards a PIN known this session is reused silently, otherwise the PIN is asked and **refused if it doesn't match the collection's key check** (one PIN for the whole collection). |
| `player/vmde_worker.py` | `VmdeWorker(QObject)` on a **third** `QThread` owned by `PlaylistController` (alongside `_ScanWorker` and `MotionScanWorker`). Slot `run(mode, paths, CryptoJob)` encrypts / decrypts each file into a new file next to it, then **verifies** it (first + last 64 KiB through `VmdeReader` vs. plaintext; a failed check deletes the output). Per-file outcome via `file_done(src, dst, outcome, msg)` — `ok` / `skipped` (already protected / not protected) / `locked` (no PIN) / `failed` / `cancelled`; byte-based `progress(i, n, done, total)`; `cancel()` (threading.Event — called directly, not via a signal, same reason as the motion scan). |
| `player/i18n.py` | Minimal i18n: `tr(key)` returns the translation for the current language, falling back to the key itself (English). `set_language(code)` loads `player.locales.<code>` via `importlib` (unknown code → English); `available_languages()` / `current_language()`. `main.py` calls `set_language(AppSettings().language())` before building the window, so a language change takes effect after restart. |
| `player/locales/{en,ru,uk}.py` | One `STRINGS` dict per locale, keyed by the English source string. Loaded dynamically — hence the PyInstaller hidden imports. New `tr()` keys must be added to `ru` and `uk` (checked by `tests/test_i18n.py` for the motion keys). |
| `player/about_dialog.py` | `AboutDialog` (Help → About): app name, `__version__`, GitHub link from `player/version.py`. |
| `player/version.py` | `__version__`, `APP_NAME`, `GITHUB_URL`. CI patches the build number into `__version__`. |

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

**Keep zoom (⊕).** A checkable corner button (`MainWindow._keep_zoom_btn` → `VideoWidget.set_keep_zoom(on)`). Off (default, every startup — not persisted): `open_file()` resets zoom/pan as before. On: `open_file()` keeps `_zoom` / `_pan_x` / `_pan_y` for every load (playlist advance, prev/next, dialog, drop). Un-checking does not reset the current view — it only affects the next load. Pan is in fractions of the picture, so videos with the same aspect ratio show the same region; a different aspect ratio may show a slightly different area.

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
| `Ctrl+L` | Toggle the playlist dock |
| `[` | Set / clear marker A |
| `]` | Set / clear marker B |

### Drag & drop file validation

`MainWindow.dropEvent` collects every local path, accepts the drop and defers the real work to `_handle_drop(paths)` via `QTimer.singleShot(0, …)` — inside `dropEvent` the source app (Explorer) is still in its modal drag loop and owns the foreground, so a dialog opened there (the PIN prompt for a protected file) would get no keyboard focus and would block Explorer. `_handle_drop` splits the paths into files and directories:

- **Exactly one plain file, no folders** → `_drop_replace()`: legacy behaviour. The extension is checked against `media_scan.KNOWN_VIDEO_EXTS`; if unknown, `media_scan.probe_video_content()` reads the first 16 bytes and checks magic signatures (MP4/MOV `ftyp`, MKV `\x1a\x45\xdf\xa3`, AVI `RIFF…AVI `, MPEG-PS `\x00\x00\x01\xba`, FLV `FLV\x01`, WMV `\x30\x26\xb2\x75`, protected `.vmde` `VIDMDENC`). Failing both → rejected with a status-bar message. `.m`/`.mp` → `demuxer_format='mp4'`. On success `_playing_from_playlist` is cleared and `PlaylistController.clear_current_highlight()` un-bolds the queue.
- **A folder, or more than one file** → the playlist dock is shown and `PlaylistController.enqueue(paths, play_first=True)` takes over (folders scanned recursively on a worker thread; the first newly-added item starts playing).

A drop **onto the playlist dock itself** always only appends (`PlaylistDock` → `external_paths_dropped` → `PlaylistController._on_external_dropped`, which routes a single `*.vidmd.json` file to `load_from_file` — same check as `MainWindow.dropEvent` — and everything else to `enqueue(..., play_first=False)`).

### Playlist

A `QDockWidget` (`PlaylistDock`, right dock area by default, hidden at startup, toggled via **View → Playlist** / `Ctrl+L` / the **▤** corner button; also floatable and dockable left). The **queue contents** are session-only; the dock's position/size/visibility and the repeat/shuffle toggles are persisted (see **Persistence** below).

- `PlaylistController` owns the pure-logic `PlaylistModel` and emits `play_path(str)` → `MainWindow._play_from_playlist(path)`, which sets `_playing_from_playlist = True` and calls the shared `_load_path()`.
- **Auto-advance:** `MainWindow._on_end_reached` — in the loop-off branch, before the normal stop — checks `_playing_from_playlist and _playlist.has_active_next()`; if so it calls `_playlist.advance()` and returns. The `↺` control-bar loop takes precedence over playlist advance.
- **Repeat modes** (`RepeatMode` in `playlist_model.py`): `OFF` (stop after last), `ALL` (wrap), `ONE` (replay current). The repeat button cycles them; a separate **Shuffle** toggle sets `PlaylistModel.shuffle` — each shuffle lap visits every item once, then reshuffles on wrap.
- **Missing files:** `advance()`/`go_prev()` call `os.path.exists` on each candidate, `mark_missing()` the ones that are gone (greyed + `(missing)` in the list) and skip to the next, with a bounded guard against an all-missing loop.
- **Folder scan** runs on `PlaylistController._ScanWorker` in a `QThread`; `shutdown()` (from `closeEvent`) joins it. `media_scan.scan_folder()` walks recursively, keeps only `KNOWN_VIDEO_EXTS`, sorts with `natural_key`, and stops at 5000 files.
- Full screen hides the dock and restores its prior visibility on exit (`_dock_visible_before_fs`) — except in motion-detector mode, where the dock stays as it is.
- **Remove selected / delete from disk.** The 🗑 **Remove selected** button and the `Delete` key (handled in `_DropList.keyPressEvent`) both drop the selected rows from the queue only. Holding **Shift** — `Shift+Delete`, or `Shift`-click on the button — additionally erases the underlying files from disk: `PlaylistController._remove(rows, delete_from_disk=True)` shows a `QMessageBox` confirmation («Хотите ли вы удалить файлы с диска?» + permanent-delete warning), `os.remove()`s each still-existing file (`_erase_files` collects per-file `OSError`s into a follow-up warning), then removes the rows. Cancelling the confirmation aborts the whole operation; `(missing)` selections skip straight to queue removal with no prompt. After any removal `_remove` calls `PlaylistDock.select_row()` to select the row that followed the last removed one (or the new last row when the tail was removed). The button emits `remove_requested(list, bool)`; the dock reads the live modifier via `QApplication.keyboardModifiers()`.
- **Selection is preserved by path** across every `PlaylistDock.set_entries()` rebuild (it re-selects the same items after a move / reorder / refresh), so the ▲/▼ buttons can be clicked repeatedly on one item. The *playing* item is shown only in **bold** — it does not steal the selection.
- **Persistence** (`MainWindow._restore_playlist_ui_state` / `_save_playlist_ui_state`, called from `__init__` / `closeEvent`): the main-window size/position ride on `QWidget.saveGeometry()`/`restoreGeometry()` (`AppSettings.window_geometry`); the dock's area, size, floating state and visibility ride on `QMainWindow.saveState()`/`restoreState()` (`AppSettings.window_state`, dock `objectName('playlistDock')`). **Geometry is restored before state** — `restoreState()` sizes the dock relative to the window, so if the window isn't its saved size first the dock gets clamped to its minimum. `repeat` mode and `shuffle` are separate `AppSettings` keys re-applied via `PlaylistController.apply_persisted_state()`. The queue itself is session-only. If no saved state exists the dock starts hidden.
- **Dock separator / resize.** There is no `QSplitter` — the drag handle is `QMainWindow`'s dock separator, positioned within `centralWidgetMinWidth + dockMinWidth ≤ windowWidth`. If that sum exceeds the window width the layout is over-constrained and the separator appears frozen until the whole window is enlarged. Two things keep the range usable: the playlist toolbars use `FlowLayout` so `dockMinWidth ≈ 80 px` (down from ≈ 800), and `VideoWidget.setMinimumSize(160, 90)` (down from 320×240) shrinks the central floor. `MainWindow` also clears `QMainWindow.AnimatedDocks` (the animation can settle on a stale geometry with a `QOpenGLWidget` central widget) and re-asserts geometry via `_nudge_dock_layout` on `topLevelChanged`. The **maximum** dock width is still `windowWidth − ControlBar.minimumSizeHint().width()` (≈ 1004 px) — widen the window to make the dock wider.

#### Save / load the queue

The queue is never auto-persisted, but it can be saved to and loaded from a **JSON playlist file** (`*.vidmd.json`) via **File → Save Playlist… / Open Playlist…**. `player/playlist_io.py` holds the pure format logic; `PlaylistController.save_to_file(path)` / `load_from_file(path)` do the model wiring (dialogs live in `MainWindow._save_playlist_dialog` / `_open_playlist_dialog`).

- **Path form is automatic, per item.** A video on the same drive as the playlist file is stored **relative** to the playlist file's folder (forward slashes); one on another drive is stored **absolute**. The doc's `path_mode` field (`relative` / `absolute` / `mixed`) is informational only. So moving the whole video folder together with its `.vidmd.json` keeps relative entries working; moving only the `.vidmd.json` keeps absolute entries working.
- **Load resolution / fallback chain** (`playlist_io.from_json`, per entry): absolute path as-is → relative to the playlist folder → **basename** in the playlist folder → best-guess path (shown greyed `(missing)` via the existing `mark_missing` mechanism). The basename step lets an absolute-path playlist still resolve after the folder moved as a unit.
- **Open = append + dedup.** `load_from_file` calls `PlaylistModel.add_paths()` (dedups by normalized path), so opening a playlist merges into the current queue rather than replacing it. `repeat` / `shuffle` from the file are re-applied through `apply_persisted_state()`.
- **Drag & drop** a `*.json` file onto the window → `MainWindow.dropEvent` routes it to `load_from_file` (checked before the single-file "replace current video" branch via `playlist_io.looks_like_playlist`); a `.json` that isn't a valid playlist raises a warning dialog rather than being played.
- The format carries a `vidmd_playlist` integer schema-version marker (`SCHEMA_VERSION`); `from_json` raises `ValueError` without it or on malformed JSON.

### Motion-detection utility

A toggleable **motion-detector mode** that scans every video in the queue, flags the ones with **no** motion, and lets you jump straight to where motion starts in the others. Intended for sorting through folders of mostly-static footage.

- **Mode toggle.** **View → Motion detector mode** or the **🎥** corner button → `MainWindow._set_motion_mode(on)`. All motion UI is gated behind it: the 🔍 analyze button (dock toolbar), the amber/green row highlights, and the 🎯 jump-to-motion button (control bar). While the mode is on, the playlist dock is forced visible (prior visibility saved in `_dock_visible_before_motion_mode` and restored on exit), its close button is removed (`DockWidgetClosable` cleared), the ▤ button / **View → Playlist** are disabled, and full screen leaves the dock alone. During a scan the mode toggle itself is disabled (`scanning_changed`).
- **Starting a scan.** The **🔍** button → `analyze_motion_requested` → `PlaylistController.analyze_motion()` (there is no menu item for it).

- **Pure logic** is in `player/motion_detector.py` (unit-tested, no Qt/mpv); the **scanner** is `MotionScanWorker` in `player/motion_worker.py` — a hidden `mpv.MPV(vo='null', ao='null')` on its own `QThread` owned by `PlaylistController` (a second worker thread alongside `_ScanWorker`).
- **Metric.** Each sampled frame is grabbed via `screenshot-raw 'video'` and reduced by `downsample_gray()` to a packed 64×36 grayscale buffer. `frame_diff_score()` is the mean absolute difference (0–255) between two consecutive samples. A file **has motion** as soon as one pair exceeds the threshold (early-exit); otherwise it has none.
- **Sensitivity → threshold.** `sensitivity_to_threshold()` maps the 1–100 `AppSettings.motion_sensitivity()` onto a log curve from `THRESH_MAX`=20 (least sensitive) to `THRESH_MIN`=0.4 (most sensitive); the default 50 ≈ 2.8, above sensor-noise MAD but below real subject motion.
- **Sampling step.** `AppSettings.motion_sample_value()` + `motion_sample_unit()` (`'seconds'` or `'frames'`, converted with the container fps). `build_sample_positions(duration, interval, max_samples=240)` **always** includes `0.0` and `duration − 0.05` (the true last frame, even when it isn't on a step boundary — a hard requirement), dedups within 1e-6, and evenly thins the interior if it would exceed the cap.
- **Seek modes.** First frame: no seek (already decoded while paused). Interior: fast `'keyframes'`, **escalated to `'exact'`** for that one sample when `time-pos` shows the keyframe seek didn't advance (sparse-GOP files would otherwise compare identical frames). Last frame: `'exact'` (with a keyframe fallback near the end).
- **Results.** `file_analyzed(path, bool|None, motion_ts_s)` → `PlaylistController._on_motion_file` → `PlaylistModel.mark_motion(i, result, motion_ms)` (lookup by path, so it survives reorder). `False` → amber `(no motion)`; `True` → green `(motion at MM:SS)`; `None` (couldn't decide — load failure, < 2 frames, e.g. a sub-second clip) → un-highlighted. The motion timestamp is the last static sample before the threshold was crossed. Targeted entries are reset to `None` when a scan starts. `_refresh()` runs once per progress tick, not per file.
- **Progress / cancel.** No modal dialog — a modal `QProgressDialog` combined with always-on-top could leave the window unmovable. Instead an **inline progress row** in the dock (`show_scan_progress` / `update_scan_progress` / `hide_scan_progress`). Its Cancel button → `scan_cancel_requested` → `PlaylistController._on_cancel_scan()`, which calls `worker.cancel()` **directly** on the GUI thread: `analyze()` blocks the worker thread's event loop, so a queued cross-thread signal to the worker would never be delivered until the scan ended. `analyze_motion()` early-returns while a run is active (`_motion_active`).
- **Playlist during a scan.** `PlaylistDock.set_scanning(True)` freezes add files / add folder / clear / ▲▼ / 🔍 and drag-reorder (which would collide with the per-tick repaint). Playing a row and removing / deleting rows stay allowed: the worker walks its own captured path list, and `_remove()` calls `worker.skip(path)` for every removed path so it is dropped from the run (checked before each file and before each sample).
- **Jump to motion.** `play_path(path, motion_ms)` → `MainWindow._play_from_playlist(path, start_ms)` → `video_widget.open_file(..., start_ms=)`, so a file opened from the playlist **starts at the detected motion**. The **🎯** control-bar button (`jump_to_motion_clicked` → `_on_jump_to_motion_clicked`) seeks to `_current_motion_ms` on demand; it is enabled only when that is known. If a scan analyzes the currently playing entry, `current_motion_updated` refreshes `_current_motion_ms`. A file opened outside the playlist (dialog / drop-replace) clears it.
- **Scope.** Whole playlist, or just the dock's current selection when any rows are selected (`PlaylistDock.selected_paths()`). Missing / nonexistent files are skipped. The `motion` / `motion_ms` fields are session-only (not written to `*.vidmd.json`).

### Protected files (.vmde)

Files can be converted to a Vidmd-only format that other players (anything ffmpeg-based) reject: **Tools → Protect files (encrypt)… / Unprotect files (decrypt)…** or the **🔒** button (popup menu) on the playlist toolbar. Threat model: keep casual users / other players from opening the files — not DRM.

- **Format** (`player/vmde.py`): 4 KiB header + original bytes under AES-256-CTR; key = PBKDF2-HMAC-SHA256(PIN, salt, 600 000). CTR → O(1) random access, so seek / frame-back-step / thumbnails / motion scan behave exactly as with the original (verified byte-identical frames). Recognized by the `VIDMDENC` magic — **any extension** plays (`probe_video_content`); folder scans still match by extension only (`.vmde` is in `KNOWN_VIDEO_EXTS`).
- **Playback** (`player/vmde_stream.py`): every mpv instance registers `vidmd://`; `mpv_path()` maps protected paths to it. Decryption is in memory only — no plaintext temp file.
- **One PIN per collection.** `AppSettings.vmde_salt` (random, created on first encryption) + `vmde_key_check`; the PIN itself is never stored. Entered PINs live in `vmde.keyring` for the session (derived keys cached per salt, so the 0.3 s PBKDF2 runs once). Files encrypted with another salt/PIN still open — the prompt simply asks again («Неверный PIN» → retry).
- **Encrypt / decrypt workflow** (`PlaylistController.protect_files` / `unprotect_files`): scope = selection, else the whole queue; only files of the right kind. Results are written next to the source (`video.mp4` → `video.vmde`; decrypt restores the extension from the header; collisions → `name (1).ext`), verified, and inserted **right after** their source (`PlaylistModel.insert_after`). Protected rows are **blue** with a `🔒` prefix (`PlaylistEntry.protected`, filled lazily by `_fill_protected`; missing-grey and motion-mode colours win). Originals are never touched — the user deletes them with `Delete` / `Shift+Delete`. Files whose converted twin (made this session) is still queued are skipped on a re-run (`_twins`), so repeating the command doesn't create `name (2)` duplicates. Progress uses the dock's inline row (`show_scan_progress(..., text)` / `set_scan_progress_text`); its Cancel button routes to the crypto worker while a crypto run is active. A summary box (protected / skipped / wrong PIN / failed + details) ends the run. Motion scan and crypto runs are mutually exclusive (`PlaylistController.is_busy()`).
- `cryptography` is a runtime dependency (`requirements.txt`, also in `requirements-test.txt`).

### Status-bar media info

Left: file name. Right: one `_MediaInfoLabel` (`main_window.py`) showing `container · codec · W×H · FPS`. Its tooltip appears **only over that label** and is built at the moment it is shown (`QEvent.ToolTip` → `MainWindow._media_tooltip_html`), so values like the file size are read fresh without any timer. All mpv data comes from cached observer values (`file-format`, `track-list`, `video-params`, `frame-drop-count`, `decoder-frame-drop-count`) exposed via `VideoWidget.media_info()` — the hover never calls into mpv (same deadlock rule as `position_ms()`). The file size is read with `os.path.getsize`. `file-format` / `track-list` changes emit `length_changed` → `_update_status_bar`.

### Always on top

Toggled by the 📌 button in the menu-bar corner widget; persisted via `AppSettings.always_on_top()` and re-applied by `restore_window_flags()` after `show()`. Implemented in `MainWindow._on_always_on_top_toggled` via `ctypes.windll.user32.SetWindowPos` with `HWND_TOPMOST` (`-1`) / `HWND_NOTOPMOST` (`-2`), `SWP_NOMOVE | SWP_NOSIZE` (`0x0003`).

### Progress bar hover preview

When the mouse moves over the progress bar without a button held, `ProgressBar` emits `hovered_ms(ms)`. `MainWindow` connects this to two slots: `_on_progress_hover` (sets `_thumb_hover_active = True`) and `ThumbnailWorker.request_thumbnail` (queued, cross-thread). When the mouse leaves, `hover_left` fires `_on_hover_left` which hides the popup and clears the flag.

`ThumbnailWorker` runs in a `QThread`. Its debounce `QTimer` (created in `_init_timer` after `QThread.started` to ensure correct thread affinity) either fires immediately (`start(0)`) when the worker is idle, or after a 30 ms window when busy. `_process_pending` seeks the hidden mpv instance to the target position (`'keyframes'` mode for speed), waits for `playback-restart` via `threading.Event`, then calls `screenshot-raw 'video'`. The raw `bgr0` frame is wrapped as `QImage.Format_ARGB32`, converted to `Format_RGB32` (fills A=0 → 0xFF), and scaled to the configured thumbnail size. `thumbnail_ready(ms, QImage)` is auto-delivered to the main thread via Qt's queued connection.

`MainWindow._on_thumbnail_ready` calls `PreviewPopup.update_thumbnail` then `show_at(cursor_x, bar_top_y, window_rect)`. The popup has `WA_TransparentForMouseEvents` so it never interferes with hover events.

Thumbnail size (160×90 / 240×135 / 320×180, default 240×135) is persisted in `AppSettings.thumbnail_size()` and editable via `SettingsDialog`. Changing the size re-calls `_notify_worker_file` which rebuilds the hidden mpv instance with the new dimensions.

`MainWindow.closeEvent` emits `_thumb_shutdown` (queued → `ThumbnailWorker.shutdown`) then calls `thread.quit()` / `thread.wait(3000)` to ensure clean teardown before the window is destroyed.

### Debug logging

The log-icon button in the menu-bar corner widget calls `debug_log.logger.set_enabled(on, path=custom)`, where `custom` comes from `AppSettings.log_path()`. The default log path is `vidmd_debug.log` next to `main.py` (not in the home directory). A custom path can be set in **Settings → Advanced → Log file** via a text field with a browse button. When enabled, seek, frame-step, and zoom operations are logged with millisecond timestamps. The log may be written from mpv callbacks (on internal threads), so `_Logger` uses a `threading.Lock`.
