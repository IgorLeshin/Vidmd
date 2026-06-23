from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFormLayout, QSpinBox,
    QDialogButtonBox, QComboBox,
)

from player.theme import THEMES, THEME_AUTO, apply as apply_theme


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


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Настройки')
        self._settings = settings
        self._original_theme = settings.theme()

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

        layout = QFormLayout(self)
        layout.addRow('Шаг перемотки:', self._spin)
        layout.addRow('Тема:', self._theme_combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self.setMinimumWidth(320)

    def _on_theme_preview(self):
        apply_theme(QApplication.instance(), self._theme_combo.currentData())

    def _save_and_accept(self):
        self._settings.set_seek_step_ms(self._spin.value())
        self._settings.set_theme(self._theme_combo.currentData())
        self.accept()

    def reject(self):
        apply_theme(QApplication.instance(), self._original_theme)
        super().reject()
