# Portable settings (INI next to the player)

**Status:** idea, not started.

**Goal:** settings live in a file in the player's folder, so copying the
player (e.g. to another PC or a USB stick) copies the settings too.

## Current state

All settings go through `AppSettings` (`player/settings.py`), which creates
`QSettings('Vidmd', 'VideoPlayer')` in its `__init__`. On Windows that is the
registry key:

```
HKEY_CURRENT_USER\Software\Vidmd\VideoPlayer
```

Nothing else in the app writes to the registry (`player/theme.py` only *reads*
the system `AppsUseLightTheme` value for the auto theme).

Stored keys:

| Group | Keys |
|---|---|
| Playback | `seek_step_ms`, `volume`, `speeds` (JSON), `frame_intervals` (JSON), `thumbnail_size` |
| Interface | `theme`, `language`, `always_on_top` |
| Paths | `last_dir`, `log_path` |
| Window / playlist dock | `window_geometry`, `window_state` (`QByteArray` blobs), `playlist_repeat`, `playlist_shuffle` |
| Motion detector | `motion_sensitivity`, `motion_sample_value`, `motion_sample_unit` |
| Protected files | `vmde_salt`, `vmde_key_check` (hex; the PIN itself is never stored) |

`AppSettings()` is instantiated in `main.py` (to read the language before the
window is built) and in `MainWindow.__init__`.

## Proposal

**Portable mode with a fallback:**

1. If `vidmd.ini` exists next to the player **or** the folder is writable →
   `QSettings(ini_path, QSettings.IniFormat)`.
2. Otherwise → `%APPDATA%\Vidmd\vidmd.ini` (or keep the registry as today).
3. **One-time migration:** if the chosen INI does not exist yet but the
   registry key has values, copy them over (`allKeys()` → `value()` /
   `setValue()`). Leave the registry untouched (or delete it — decide then).

Since everything already goes through `AppSettings`, the change is local:
`AppSettings.__init__` + a path-resolving helper + the migration. Value
formats, `SettingsDialog` and the rest of the code stay as they are.

### "The player's folder"

- Frozen (PyInstaller): `os.path.dirname(sys.executable)` — the folder with
  `vidmd.exe`. **Not** `sys._MEIPASS` (that is `_internal\`, replaced by every
  build).
- From source: the folder with `main.py`. Add `vidmd.ini` to `.gitignore`.
- Compute it once in one place (e.g. a small helper module) so `settings.py`
  and `debug_log.py` agree.

## Risks / things to keep in mind

1. **Write permissions** — the main risk. In `C:\Program Files\...` a normal
   user can't write; `QSettings` then silently drops writes (only visible via
   `status()` → `AccessError`) and settings get "forgotten". Hence the
   writability check + fallback above.
2. **Updates.** Unpacking a new release over the old folder keeps the INI;
   unpacking into a new folder loses it unless copied. **The release zip must
   never contain `vidmd.ini`**, or an update would overwrite user settings.
   Check `vidmd.spec` / `build.yml` don't pick it up.
3. **Existing users.** Without the migration everyone's settings reset after
   the update.
4. **Machine-specific values.**
   - `last_dir`, `log_path` are absolute paths that may not exist on another
     PC — harmless (dialog falls back to default; empty `log_path` = default).
   - `window_geometry` on a PC with different monitors — `restoreGeometry`
     usually puts the window back onto a visible screen; verify.
5. **`vmde_salt` / `vmde_key_check`** travel with the folder — that's a plus
   (same PIN collection on the other PC). Not a security regression: the salt
   and key check are already in every `.vmde` file header.
6. **INI value round-trips.** `QSettings` handles `@ByteArray(...)`, bools and
   ints, and quotes strings with commas/quotes — but the JSON strings
   (`speeds`, `frame_intervals`) should get an explicit round-trip test
   through a real `IniFormat` file in a temp dir.
7. **Two instances** share one file — `QSettings` uses a lock file, no
   corruption; last writer wins (same as the registry today).

## Related: debug log default path

`debug_log._Logger.default_path()` puts `vidmd_debug.log` next to the
`player/` package. In the frozen build that resolves to `_internal\`, not the
folder with `vidmd.exe`. Worth fixing together with this item, using the same
"player folder" helper.

## Plan

- [ ] Helper: resolve the player folder (frozen vs. source).
- [ ] Helper: choose the INI path (portable if present/writable, else
      `%APPDATA%`), check writability by actually creating a temp file.
- [ ] `AppSettings.__init__` → `QSettings(path, QSettings.IniFormat)`.
- [ ] One-time migration from `HKCU\Software\Vidmd\VideoPlayer`.
- [ ] `.gitignore`: `vidmd.ini`; make sure the build doesn't bundle it.
- [ ] Debug log default path → player folder (see above).
- [ ] Tests: path selection (writable / read-only / existing INI), migration,
      INI round-trip of every key type (JSON strings, `QByteArray`, bool, int,
      float).
- [ ] Docs: `CLAUDE.md` (settings row, module table), README (where settings
      live, how to carry them over).
