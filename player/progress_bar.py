from PyQt5.QtWidgets import QSlider, QStyle
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPainter, QColor


class ProgressBar(QSlider):
    seeked = pyqtSignal(int)  # ms position when user clicks/drags

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self._user_seeking = False
        self._marker_a_ms: int | None = None
        self._marker_b_ms: int | None = None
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

    def set_markers(self, a_ms: int | None, b_ms: int | None):
        self._marker_a_ms = a_ms
        self._marker_b_ms = b_ms
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        a, b = self._marker_a_ms, self._marker_b_ms
        if a is None and b is None:
            return
        mx = self.maximum()
        if mx <= 0:
            return
        painter = QPainter(self)
        W = self.width()
        STRIP_Y, STRIP_H, TICK_W = 2, 4, 3

        def x(ms):
            return QStyle.sliderPositionFromValue(0, mx, ms, W)

        if a is not None and b is not None:
            xa, xb = x(a), x(b)
            painter.fillRect(min(xa, xb), STRIP_Y, max(abs(xb - xa), 1), STRIP_H,
                             QColor(255, 180, 0, 200))
        else:
            if a is not None:
                painter.fillRect(x(a) - TICK_W // 2, STRIP_Y, TICK_W, STRIP_H,
                                 QColor(0, 200, 80, 230))
            if b is not None:
                painter.fillRect(x(b) - TICK_W // 2, STRIP_Y, TICK_W, STRIP_H,
                                 QColor(220, 60, 60, 230))
        painter.end()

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
