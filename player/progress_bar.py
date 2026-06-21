from PyQt5.QtWidgets import QSlider, QStyle
from PyQt5.QtCore import Qt, pyqtSignal


class ProgressBar(QSlider):
    seeked = pyqtSignal(int)  # ms position when user clicks/drags

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self._user_seeking = False
        self.setMinimum(0)
        self.setMaximum(0)
        self.setEnabled(False)
        self.setFixedHeight(20)

    def set_position_ms(self, ms: int):
        if not self._user_seeking:
            self.blockSignals(True)
            self.setValue(ms)
            self.blockSignals(False)

    def set_duration_ms(self, ms: int):
        self.setMaximum(ms)
        self.setEnabled(ms > 0)

    def _value_from_pos(self, x: int) -> int:
        return QStyle.sliderValueFromPosition(
            self.minimum(), self.maximum(), x, self.width()
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            val = self._value_from_pos(event.x())
            self._user_seeking = True
            self.setValue(val)
            self.seeked.emit(val)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._user_seeking:
            val = self._value_from_pos(event.x())
            self.setValue(val)
            self.seeked.emit(val)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._user_seeking = False
        super().mouseReleaseEvent(event)
