import json
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFormLayout, QSpinBox,
    QDialogButtonBox, QComboBox, QListWidget,
    QHBoxLayout, QPushButton, QVBoxLayout, QWidget, QInputDialog,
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


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Настройки')
        self._settings = settings
        self._original_theme = settings.theme()
        self._speeds = list(settings.speeds())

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

        layout = QFormLayout(self)
        layout.addRow('Шаг перемотки:', self._spin)
        layout.addRow('Тема:', self._theme_combo)
        layout.addRow('Скорости:', speed_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self.setMinimumWidth(380)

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

    def _on_theme_preview(self):
        apply_theme(QApplication.instance(), self._theme_combo.currentData())

    def _save_and_accept(self):
        self._settings.set_seek_step_ms(self._spin.value())
        self._settings.set_theme(self._theme_combo.currentData())
        self._settings.set_speeds(self._speeds)
        self.accept()

    def reject(self):
        apply_theme(QApplication.instance(), self._original_theme)
        super().reject()
