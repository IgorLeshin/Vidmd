from PyQt5.QtCore import Qt, QRect
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QWidget, QLabel, QVBoxLayout


def _fmt_ms(ms: int) -> str:
    total_s = int(ms / 1000)
    m, s = divmod(total_s, 60)
    h, m = divmod(m, 60)
    return f'{h:02d}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


class PreviewPopup(QWidget):
    _GAP = 8   # px gap between popup bottom and progress bar top

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.ToolTip | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

        self._img_label = QLabel()
        self._img_label.setAlignment(Qt.AlignCenter)
        self._img_label.setFixedSize(240, 135)

        self._tc_label = QLabel()
        self._tc_label.setAlignment(Qt.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        layout.addWidget(self._img_label)
        layout.addWidget(self._tc_label)

        self.setStyleSheet(
            'PreviewPopup { background: #1a1a1a; border: 1px solid #555; }'
            'QLabel { color: #e0e0e0; font-size: 11px; }'
        )

    def set_size(self, thumb_w: int, thumb_h: int):
        self._img_label.setFixedSize(thumb_w, thumb_h)
        self.adjustSize()

    def update_thumbnail(self, image: QImage, ms: int):
        self._img_label.setFixedSize(image.width(), image.height())
        self._img_label.setPixmap(QPixmap.fromImage(image))
        self._tc_label.setText(_fmt_ms(ms))
        self.adjustSize()

    def show_at(self, global_x: int, bar_top_y: int, window_rect: QRect):
        self.adjustSize()
        w, h = self.width(), self.height()
        x = global_x - w // 2
        y = bar_top_y - h - self._GAP
        x = max(window_rect.left(), min(x, window_rect.right() - w))
        y = max(window_rect.top(), y)
        self.move(x, y)
        if not self.isVisible():
            self.show()

    def hide_popup(self):
        self.hide()