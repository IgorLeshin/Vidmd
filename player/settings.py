import json
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFormLayout, QSpinBox,
    QDialogButtonBox, QComboBox, QListWidget,
    QHBoxLayout, QPushButton, QVBoxLayout, QWidget, QInputDialog,
    QRadioButton, QDoubleSpinBox, QLabel, QLineEdit, QFileDialog,
    QTabWidget, QSizePolicy,
)

from player.theme import THEME_AUTO, apply as apply_theme
from player.i18n import tr, available_languages

_DEFAULT_SPEEDS = [
    ('0.25x', 0.25),
    ('0.5x', 0.5),
    ('0.75x', 0.75),
    ('1x', 1.0),
    ('1.5x', 1.5),
    ('2x', 2.0),
]

DEFAULT_FRAME_INTERVALS = [
    ('1 fps',   1000.0),
    ('2 fps',    500.0),
    ('4 fps',    250.0),
    ('10 fps',   100.0),
    ('25 fps',    40.0),
    ('200 ms',   200.0),
]

DEFAULT_MOTION_SENSITIVITY = 50       # 1..100
DEFAULT_MOTION_SAMPLE_VALUE = 1.0     # step between sampled frames
DEFAULT_MOTION_SAMPLE_UNIT = 'seconds'


def _speed_label(val: float) -> str:
    return f'{val:g}x'


class AppSettings:
    def __init__(self):
        self._s = QSettings('Vidmd', 'VideoPlayer')

    def seek_step_ms(self) -> int:
        return self._s.value('seek_step_ms', 5000, int)

    def set_seek_step_ms(self, ms: int):
        self._s.setValue('seek_step_ms', ms)

    def last_directory(self) -> str:
        return self._s.value('last_dir', '', str)

    def set_last_directory(self, path: str):
        self._s.setValue('last_dir', path)

    def volume(self) -> int:
        return self._s.value('volume', 80, int)

    def set_volume(self, v: int):
        self._s.setValue('volume', v)

    def theme(self) -> str:
        return self._s.value('theme', THEME_AUTO, str)

    def set_theme(self, t: str):
        self._s.setValue('theme', t)

    def always_on_top(self) -> bool:
        return self._s.value('always_on_top', False, bool)

    def set_always_on_top(self, v: bool):
        self._s.setValue('always_on_top', v)

    def language(self) -> str:
        return self._s.value('language', 'en', str)

    def set_language(self, code: str):
        self._s.setValue('language', code)

    def speeds(self):
        raw = self._s.value('speeds', None, str)
        if raw:
            try:
                data = json.loads(raw)
                return [(str(item[0]), float(item[1])) for item in data]
            except Exception:
                pass
        return list(_DEFAULT_SPEEDS)

    def set_speeds(self, speeds):
        self._s.setValue('speeds', json.dumps(speeds))

    def frame_intervals(self):
        raw = self._s.value('frame_intervals', None, str)
        if raw:
            try:
                data = json.loads(raw)
                return [(str(item[0]), float(item[1])) for item in data]
            except Exception:
                pass
        return list(DEFAULT_FRAME_INTERVALS)

    def set_frame_intervals(self, intervals):
        self._s.setValue('frame_intervals', json.dumps(intervals))

    def log_path(self) -> str:
        return self._s.value('log_path', '', str)

    def set_log_path(self, path: str):
        self._s.setValue('log_path', path)

    # ---- Playlist dock (window chrome only — never the queue contents) ---- #

    def window_geometry(self):
        """Opaque QByteArray from QWidget.saveGeometry(), or None if unset."""
        return self._s.value('window_geometry', None)

    def set_window_geometry(self, geometry):
        self._s.setValue('window_geometry', geometry)

    def window_state(self):
        """Opaque QByteArray from QMainWindow.saveState(), or None if unset."""
        return self._s.value('window_state', None)

    def set_window_state(self, state):
        self._s.setValue('window_state', state)

    def playlist_repeat(self) -> int:
        return self._s.value('playlist_repeat', 0, int)

    def set_playlist_repeat(self, mode: int):
        self._s.setValue('playlist_repeat', int(mode))

    def playlist_shuffle(self) -> bool:
        return self._s.value('playlist_shuffle', False, bool)

    def set_playlist_shuffle(self, on: bool):
        self._s.setValue('playlist_shuffle', bool(on))

    # ---- motion-detection utility ---- #

    _MOTION_SAMPLE_UNITS = ('seconds', 'frames')

    def motion_sensitivity(self) -> int:
        try:
            v = int(self._s.value('motion_sensitivity',
                                  DEFAULT_MOTION_SENSITIVITY, int))
        except (TypeError, ValueError):
            return DEFAULT_MOTION_SENSITIVITY
        return v if 1 <= v <= 100 else DEFAULT_MOTION_SENSITIVITY

    def set_motion_sensitivity(self, v: int):
        self._s.setValue('motion_sensitivity', int(v))

    def motion_sample_value(self) -> float:
        try:
            v = float(self._s.value('motion_sample_value',
                                    DEFAULT_MOTION_SAMPLE_VALUE, float))
        except (TypeError, ValueError):
            return DEFAULT_MOTION_SAMPLE_VALUE
        return v if v > 0 else DEFAULT_MOTION_SAMPLE_VALUE

    def set_motion_sample_value(self, v: float):
        self._s.setValue('motion_sample_value', float(v))

    def motion_sample_unit(self) -> str:
        raw = self._s.value('motion_sample_unit', DEFAULT_MOTION_SAMPLE_UNIT, str)
        return raw if raw in self._MOTION_SAMPLE_UNITS else DEFAULT_MOTION_SAMPLE_UNIT

    def set_motion_sample_unit(self, unit: str):
        self._s.setValue(
            'motion_sample_unit',
            unit if unit in self._MOTION_SAMPLE_UNITS else DEFAULT_MOTION_SAMPLE_UNIT)

    # ---- protected files (.vmde) — one PIN for the whole collection ---- #
    # The salt is generated once and reused for every file encrypted on this
    # machine, so the slow PBKDF2 runs once per session. The key check lets the
    # encrypt dialog reject a PIN that differs from the collection's PIN.
    # The PIN itself is never stored.

    def _hex16(self, key: str):
        raw = self._s.value(key, '', str)
        try:
            b = bytes.fromhex(raw or '')
        except (TypeError, ValueError):
            return None
        return b if len(b) == 16 else None

    def vmde_salt(self):
        """The collection salt (16 bytes), or ``None`` if not created yet."""
        return self._hex16('vmde_salt')

    def set_vmde_salt(self, salt: bytes):
        self._s.setValue('vmde_salt', bytes(salt).hex())

    def vmde_key_check(self):
        """Key-check value of the collection PIN (16 bytes), or ``None``."""
        return self._hex16('vmde_key_check')

    def set_vmde_key_check(self, check: bytes):
        self._s.setValue('vmde_key_check', bytes(check).hex())

    _THUMB_SIZES = [(160, 90), (240, 135), (320, 180)]
    _THUMB_DEFAULT = (240, 135)

    def thumbnail_size(self) -> tuple:
        raw = self._s.value('thumbnail_size', '', str)
        for w, h in self._THUMB_SIZES:
            if raw == f'{w}x{h}':
                return (w, h)
        return self._THUMB_DEFAULT

    def set_thumbnail_size(self, w: int, h: int):
        self._s.setValue('thumbnail_size', f'{w}x{h}')


class _IntervalDialog(QDialog):
    def __init__(self, ms: float = 500.0, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Frame interval'))

        self._rb_fps = QRadioButton('fps')
        self._rb_ms  = QRadioButton('ms')
        self._spin   = QDoubleSpinBox()
        self._spin.setDecimals(1)
        self._preview_label = QLabel()

        fps_candidate = round(1000.0 / ms, 1) if ms > 0 else 2.0
        use_fps = (ms >= 50 and abs(fps_candidate - round(fps_candidate)) < 0.05)

        if use_fps:
            self._rb_fps.setChecked(True)
            self._spin.setRange(0.1, 60.0)
            self._spin.setSingleStep(0.5)
            self._spin.setValue(fps_candidate)
        else:
            self._rb_ms.setChecked(True)
            self._spin.setRange(50.0, 10000.0)
            self._spin.setSingleStep(50.0)
            self._spin.setValue(ms)

        self._update_preview()
        self._rb_fps.toggled.connect(self._on_mode_changed)
        self._spin.valueChanged.connect(self._update_preview)

        mode_widget = QWidget()
        mode_row = QHBoxLayout(mode_widget)
        mode_row.setContentsMargins(0, 0, 0, 0)
        mode_row.addWidget(self._rb_fps)
        mode_row.addWidget(self._rb_ms)
        mode_row.addStretch()

        form = QFormLayout()
        form.addRow(tr('Unit:'), mode_widget)
        form.addRow(tr('Value:'), self._spin)
        form.addRow(tr('→ interval:'), self._preview_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setMinimumWidth(300)

    def _on_mode_changed(self, fps_checked: bool):
        self._spin.blockSignals(True)
        if fps_checked:
            cur_ms = self._spin.value()
            self._spin.setRange(0.1, 60.0)
            self._spin.setSingleStep(0.5)
            fps = min(60.0, max(0.1, 1000.0 / cur_ms if cur_ms > 0 else 2.0))
            self._spin.setValue(round(fps, 1))
        else:
            cur_fps = self._spin.value()
            self._spin.setRange(50.0, 10000.0)
            self._spin.setSingleStep(50.0)
            ms = min(10000.0, max(50.0, 1000.0 / cur_fps if cur_fps > 0 else 500.0))
            self._spin.setValue(round(ms))
        self._spin.blockSignals(False)
        self._update_preview()

    def _update_preview(self):
        if self._rb_fps.isChecked():
            fps = self._spin.value()
            ms = 1000.0 / fps if fps > 0 else 0.0
        else:
            ms = self._spin.value()
        self._preview_label.setText(f'{ms:.0f} {tr("ms between frames")}')

    def result_interval(self) -> tuple:
        if self._rb_fps.isChecked():
            fps = self._spin.value()
            ms = 1000.0 / fps if fps > 0 else 500.0
            label = f'{fps:g} fps'
        else:
            ms = self._spin.value()
            label = f'{ms:g} ms'
        return label, ms


def _make_list_buttons() -> tuple:
    """Return (add, edit, remove, reset) QPushButton tuple."""
    return (
        QPushButton(tr('Add')),
        QPushButton(tr('Edit')),
        QPushButton(tr('Delete')),
        QPushButton(tr('Reset to defaults')),
    )


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Settings'))
        self._settings = settings
        self._original_theme = settings.theme()
        self._speeds = list(settings.speeds())
        self._intervals = list(settings.frame_intervals())

        self._build_ui()
        self.setMinimumWidth(420)

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        tabs = QTabWidget()

        tabs.addTab(self._build_playback_tab(), tr('Playback'))
        tabs.addTab(self._build_motion_tab(), tr('Motion detection'))
        tabs.addTab(self._build_interface_tab(), tr('Interface'))
        tabs.addTab(self._build_advanced_tab(), tr('Advanced'))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addWidget(tabs)
        root.addWidget(buttons)

    def _build_playback_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self._spin = QSpinBox()
        self._spin.setRange(100, 60000)
        self._spin.setSingleStep(500)
        self._spin.setSuffix(' ms')
        self._spin.setValue(self._settings.seek_step_ms())
        form.addRow(tr('Seek step:'), self._spin)

        # Speed list
        self._speed_list = QListWidget()
        self._speed_list.setMinimumHeight(80)
        self._speed_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._speed_list.itemDoubleClicked.connect(self._edit_speed)
        self._refresh_speed_list()

        btn_add_s, btn_edit_s, btn_rem_s, btn_rst_s = _make_list_buttons()
        btn_add_s.clicked.connect(self._add_speed)
        btn_edit_s.clicked.connect(self._edit_speed)
        btn_rem_s.clicked.connect(self._remove_speed)
        btn_rst_s.clicked.connect(self._reset_speeds)

        speed_btns = QHBoxLayout()
        for b in (btn_add_s, btn_edit_s, btn_rem_s, btn_rst_s):
            speed_btns.addWidget(b)
        speed_box = QVBoxLayout()
        speed_box.setSpacing(4)
        speed_box.setContentsMargins(0, 0, 0, 0)
        speed_box.addWidget(self._speed_list)
        speed_box.addLayout(speed_btns)
        speed_widget = QWidget()
        speed_widget.setLayout(speed_box)
        speed_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        form.addRow(tr('Speeds:'), speed_widget)

        # Frame interval list
        self._fi_list = QListWidget()
        self._fi_list.setMinimumHeight(80)
        self._fi_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._fi_list.itemDoubleClicked.connect(self._edit_interval)
        self._refresh_fi_list()

        btn_add_f, btn_edit_f, btn_rem_f, btn_rst_f = _make_list_buttons()
        btn_add_f.clicked.connect(self._add_interval)
        btn_edit_f.clicked.connect(self._edit_interval)
        btn_rem_f.clicked.connect(self._remove_interval)
        btn_rst_f.clicked.connect(self._reset_intervals)

        fi_btns = QHBoxLayout()
        for b in (btn_add_f, btn_edit_f, btn_rem_f, btn_rst_f):
            fi_btns.addWidget(b)
        fi_box = QVBoxLayout()
        fi_box.setSpacing(4)
        fi_box.setContentsMargins(0, 0, 0, 0)
        fi_box.addWidget(self._fi_list)
        fi_box.addLayout(fi_btns)
        fi_widget = QWidget()
        fi_widget.setLayout(fi_box)
        fi_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        form.addRow(tr('Frame intervals:'), fi_widget)

        return page

    def _build_motion_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self._motion_sens = QSpinBox()
        self._motion_sens.setRange(1, 100)
        self._motion_sens.setSingleStep(5)
        self._motion_sens.setValue(self._settings.motion_sensitivity())
        form.addRow(tr('Sensitivity:'), self._motion_sens)

        self._motion_value = QDoubleSpinBox()
        self._motion_value.setDecimals(2)
        self._motion_value.setRange(0.05, 3600.0)
        self._motion_value.setSingleStep(0.5)
        self._motion_value.setValue(self._settings.motion_sample_value())
        form.addRow(tr('Sample every:'), self._motion_value)

        self._motion_unit = QComboBox()
        self._motion_unit.addItem(tr('seconds'), 'seconds')
        self._motion_unit.addItem(tr('frames'), 'frames')
        self._motion_unit.setCurrentIndex(
            0 if self._settings.motion_sample_unit() == 'seconds' else 1)
        form.addRow(tr('Sample unit:'), self._motion_unit)

        note = QLabel(tr('The first and last frame of every file are always '
                         'compared. Files with no detected motion are '
                         'highlighted in the playlist.'))
        note.setWordWrap(True)
        note.setStyleSheet('color: gray; font-size: 10px;')
        form.addRow('', note)

        return page

    def _build_interface_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        # Language
        self._lang_combo = QComboBox()
        current_lang = self._settings.language()
        sel_idx = 0
        for i, (code, name) in enumerate(available_languages()):
            self._lang_combo.addItem(name, code)
            if code == current_lang:
                sel_idx = i
        self._lang_combo.setCurrentIndex(sel_idx)

        form.addRow(tr('Language:'), self._lang_combo)
        lang_note = QLabel(tr('(restart required)'))
        lang_note.setStyleSheet('color: gray; font-size: 10px;')
        form.addRow('', lang_note)

        # Theme
        from player.theme import get_themes
        self._theme_combo = QComboBox()
        current_theme = self._settings.theme()
        themes = get_themes()
        sel_theme = 0
        for i, (key, label) in enumerate(themes):
            self._theme_combo.addItem(label, key)
            if key == current_theme:
                sel_theme = i
        self._theme_combo.setCurrentIndex(sel_theme)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_preview)
        form.addRow(tr('Theme:'), self._theme_combo)

        # Thumbnail preview size
        self._thumb_combo = QComboBox()
        cur_w, cur_h = self._settings.thumbnail_size()
        sel_thumb = 1
        for i, (w, h) in enumerate(AppSettings._THUMB_SIZES):
            self._thumb_combo.addItem(f'{w}×{h}', (w, h))
            if w == cur_w and h == cur_h:
                sel_thumb = i
        self._thumb_combo.setCurrentIndex(sel_thumb)
        form.addRow(tr('Thumbnail preview:'), self._thumb_combo)

        return page

    def _build_advanced_tab(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)

        self._log_path_edit = QLineEdit()
        self._log_path_edit.setPlaceholderText(tr('(default: next to main.py)'))
        self._log_path_edit.setText(self._settings.log_path())
        browse_btn = QPushButton(tr('Browse…'))
        browse_btn.clicked.connect(self._browse_log_path)
        log_row = QHBoxLayout()
        log_row.setContentsMargins(0, 0, 0, 0)
        log_row.addWidget(self._log_path_edit)
        log_row.addWidget(browse_btn)
        log_widget = QWidget()
        log_widget.setLayout(log_row)
        form.addRow(tr('Log file:'), log_widget)

        return page

    # ------------------------------------------------------------------ #
    # Speed list
    # ------------------------------------------------------------------ #

    def _refresh_speed_list(self):
        row = self._speed_list.currentRow()
        self._speed_list.clear()
        for label, _val in self._speeds:
            self._speed_list.addItem(label)
        if 0 <= row < self._speed_list.count():
            self._speed_list.setCurrentRow(row)

    def _add_speed(self):
        val, ok = QInputDialog.getDouble(
            self, tr('Add speed'), tr('Speed value (e.g. 0.25, 1.5, 3.0):'),
            1.0, 0.01, 10.0, 2
        )
        if ok:
            self._speeds.append((_speed_label(val), val))
            self._speeds.sort(key=lambda x: x[1])
            self._refresh_speed_list()

    def _edit_speed(self, *_):
        idx = self._speed_list.currentRow()
        if idx < 0:
            return
        current_val = self._speeds[idx][1]
        val, ok = QInputDialog.getDouble(
            self, tr('Edit speed'), tr('New speed value:'),
            current_val, 0.01, 10.0, 2
        )
        if ok:
            self._speeds[idx] = (_speed_label(val), val)
            self._speeds.sort(key=lambda x: x[1])
            self._refresh_speed_list()

    def _remove_speed(self):
        idx = self._speed_list.currentRow()
        if idx < 0 or len(self._speeds) <= 1:
            return
        self._speeds.pop(idx)
        self._refresh_speed_list()

    def _reset_speeds(self):
        self._speeds = list(_DEFAULT_SPEEDS)
        self._refresh_speed_list()

    # ------------------------------------------------------------------ #
    # Frame interval list
    # ------------------------------------------------------------------ #

    def _refresh_fi_list(self):
        row = self._fi_list.currentRow()
        self._fi_list.clear()
        for label, _ms in self._intervals:
            self._fi_list.addItem(label)
        if 0 <= row < self._fi_list.count():
            self._fi_list.setCurrentRow(row)

    def _add_interval(self):
        dlg = _IntervalDialog(parent=self)
        if dlg.exec_() == QDialog.Accepted:
            label, ms = dlg.result_interval()
            self._intervals.append((label, ms))
            self._intervals.sort(key=lambda x: x[1])
            self._refresh_fi_list()

    def _edit_interval(self, *_):
        idx = self._fi_list.currentRow()
        if idx < 0:
            return
        _, ms = self._intervals[idx]
        dlg = _IntervalDialog(ms=ms, parent=self)
        if dlg.exec_() == QDialog.Accepted:
            label, ms = dlg.result_interval()
            self._intervals[idx] = (label, ms)
            self._intervals.sort(key=lambda x: x[1])
            self._refresh_fi_list()

    def _remove_interval(self):
        idx = self._fi_list.currentRow()
        if idx < 0 or len(self._intervals) <= 1:
            return
        self._intervals.pop(idx)
        self._refresh_fi_list()

    def _reset_intervals(self):
        self._intervals = list(DEFAULT_FRAME_INTERVALS)
        self._refresh_fi_list()

    # ------------------------------------------------------------------ #

    def _on_theme_preview(self):
        apply_theme(QApplication.instance(), self._theme_combo.currentData())

    def _browse_log_path(self):
        path, _ = QFileDialog.getSaveFileName(
            self, tr('Select log file'), self._log_path_edit.text() or '',
            tr('Log files (*.log);;All files (*)')
        )
        if path:
            self._log_path_edit.setText(path)

    def _save_and_accept(self):
        self._settings.set_seek_step_ms(self._spin.value())
        self._settings.set_theme(self._theme_combo.currentData())
        w, h = self._thumb_combo.currentData()
        self._settings.set_thumbnail_size(w, h)
        self._settings.set_speeds(self._speeds)
        self._settings.set_frame_intervals(self._intervals)
        self._settings.set_motion_sensitivity(self._motion_sens.value())
        self._settings.set_motion_sample_value(self._motion_value.value())
        self._settings.set_motion_sample_unit(self._motion_unit.currentData())
        self._settings.set_log_path(self._log_path_edit.text().strip())
        self._settings.set_language(self._lang_combo.currentData())
        self.accept()

    def reject(self):
        apply_theme(QApplication.instance(), self._original_theme)
        super().reject()
