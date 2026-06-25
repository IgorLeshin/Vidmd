import json
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFormLayout, QSpinBox,
    QDialogButtonBox, QComboBox, QListWidget,
    QHBoxLayout, QPushButton, QVBoxLayout, QWidget, QInputDialog,
    QRadioButton, QDoubleSpinBox, QLabel, QLineEdit, QFileDialog,
)

from player.theme import THEMES, THEME_AUTO, apply as apply_theme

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
        self.setWindowTitle('Интервал кадров')

        self._rb_fps = QRadioButton('fps')
        self._rb_ms  = QRadioButton('ms')
        self._spin   = QDoubleSpinBox()
        self._spin.setDecimals(1)
        self._preview_label = QLabel()

        # Determine initial mode: use fps if the value is a "round" fps number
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
        form.addRow('Единица:', mode_widget)
        form.addRow('Значение:', self._spin)
        form.addRow('→ интервал:', self._preview_label)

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
            self._preview_label.setText(f'{ms:.0f} ms между кадрами')
        else:
            ms = self._spin.value()
            self._preview_label.setText(f'{ms:.0f} ms между кадрами')

    def result_interval(self) -> tuple:
        if self._rb_fps.isChecked():
            fps = self._spin.value()
            ms = 1000.0 / fps if fps > 0 else 500.0
            label = f'{fps:g} fps'
        else:
            ms = self._spin.value()
            label = f'{ms:g} ms'
        return label, ms


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Настройки')
        self._settings = settings
        self._original_theme = settings.theme()
        self._speeds = list(settings.speeds())
        self._intervals = list(settings.frame_intervals())

        self._spin = QSpinBox()
        self._spin.setRange(100, 60000)
        self._spin.setSingleStep(500)
        self._spin.setSuffix(' ms')
        self._spin.setValue(settings.seek_step_ms())

        self._theme_combo = QComboBox()
        for key, label in THEMES:
            self._theme_combo.addItem(label, key)
        current = settings.theme()
        idx = next((i for i, (k, _) in enumerate(THEMES) if k == current), 0)
        self._theme_combo.setCurrentIndex(idx)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_preview)

        # Speed list
        self._speed_list = QListWidget()
        self._speed_list.setFixedHeight(130)
        self._speed_list.itemDoubleClicked.connect(self._edit_speed)
        self._refresh_speed_list()

        btn_add = QPushButton('Добавить')
        btn_edit = QPushButton('Изменить')
        btn_remove = QPushButton('Удалить')
        btn_reset = QPushButton('По умолчанию')
        btn_add.clicked.connect(self._add_speed)
        btn_edit.clicked.connect(self._edit_speed)
        btn_remove.clicked.connect(self._remove_speed)
        btn_reset.clicked.connect(self._reset_speeds)

        speed_btns = QHBoxLayout()
        for b in (btn_add, btn_edit, btn_remove, btn_reset):
            speed_btns.addWidget(b)

        speed_box = QVBoxLayout()
        speed_box.setSpacing(4)
        speed_box.addWidget(self._speed_list)
        speed_box.addLayout(speed_btns)
        speed_widget = QWidget()
        speed_widget.setLayout(speed_box)

        # Frame interval list
        self._fi_list = QListWidget()
        self._fi_list.setFixedHeight(130)
        self._fi_list.itemDoubleClicked.connect(self._edit_interval)
        self._refresh_fi_list()

        fi_add = QPushButton('Добавить')
        fi_edit = QPushButton('Изменить')
        fi_remove = QPushButton('Удалить')
        fi_reset = QPushButton('По умолчанию')
        fi_add.clicked.connect(self._add_interval)
        fi_edit.clicked.connect(self._edit_interval)
        fi_remove.clicked.connect(self._remove_interval)
        fi_reset.clicked.connect(self._reset_intervals)

        fi_btns = QHBoxLayout()
        for b in (fi_add, fi_edit, fi_remove, fi_reset):
            fi_btns.addWidget(b)

        fi_box = QVBoxLayout()
        fi_box.setSpacing(4)
        fi_box.addWidget(self._fi_list)
        fi_box.addLayout(fi_btns)
        fi_widget = QWidget()
        fi_widget.setLayout(fi_box)

        # Thumbnail preview size
        self._thumb_combo = QComboBox()
        for w, h in AppSettings._THUMB_SIZES:
            self._thumb_combo.addItem(f'{w}×{h}', (w, h))
        cur_w, cur_h = settings.thumbnail_size()
        idx = next(
            (i for i, (w, h) in enumerate(AppSettings._THUMB_SIZES)
             if w == cur_w and h == cur_h), 1
        )
        self._thumb_combo.setCurrentIndex(idx)

        # Log path
        self._log_path_edit = QLineEdit()
        self._log_path_edit.setPlaceholderText('(по умолчанию — рядом с main.py)')
        self._log_path_edit.setText(settings.log_path())
        browse_btn = QPushButton('Обзор…')
        browse_btn.clicked.connect(self._browse_log_path)
        log_row = QHBoxLayout()
        log_row.addWidget(self._log_path_edit)
        log_row.addWidget(browse_btn)
        log_widget = QWidget()
        log_widget.setLayout(log_row)

        layout = QFormLayout(self)
        layout.addRow('Шаг перемотки:', self._spin)
        layout.addRow('Тема:', self._theme_combo)
        layout.addRow('Превью (размер):', self._thumb_combo)
        layout.addRow('Скорости:', speed_widget)
        layout.addRow('Интервалы кадров:', fi_widget)
        layout.addRow('Файл лога:', log_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self.setMinimumWidth(380)

    # ------------------------------------------------------------------ #
    # Speed list
    # ------------------------------------------------------------------ #

    def _refresh_speed_list(self):
        row = self._speed_list.currentRow()
        self._speed_list.clear()
        for label, val in self._speeds:
            self._speed_list.addItem(f'{label}')
        if 0 <= row < self._speed_list.count():
            self._speed_list.setCurrentRow(row)

    def _add_speed(self):
        val, ok = QInputDialog.getDouble(
            self, 'Добавить скорость', 'Значение скорости (например 0.25, 1.5, 3.0):',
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
            self, 'Изменить скорость', 'Новое значение скорости:',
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
            self, 'Выбрать файл лога', self._log_path_edit.text() or '',
            'Лог-файлы (*.log);;Все файлы (*)'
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
        self._settings.set_log_path(self._log_path_edit.text().strip())
        self.accept()

    def reject(self):
        apply_theme(QApplication.instance(), self._original_theme)
        super().reject()
