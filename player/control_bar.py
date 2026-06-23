from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QSlider, QComboBox, QSizePolicy
)
from PyQt5.QtCore import Qt

from player.progress_bar import ProgressBar


def _fmt_ms(ms: int) -> str:
    if ms < 0:
        return '--:--'
    s = ms // 1000
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


SPEEDS = [('0.5x', 0.5), ('1x', 1.0), ('1.5x', 1.5), ('2x', 2.0)]


class ControlBar(QWidget):
    play_clicked = pyqtSignal()
    pause_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    prev_frame_clicked = pyqtSignal()
    next_frame_clicked = pyqtSignal()
    save_frame_clicked = pyqtSignal()
    seeked = pyqtSignal(int)       # ms
    volume_changed = pyqtSignal(int)
    mute_toggled = pyqtSignal()
    speed_changed = pyqtSignal(float)
    log_toggled = pyqtSignal(bool)
    always_on_top_toggled = pyqtSignal(bool)

    def __init__(self, initial_volume: int = 80, initial_always_on_top: bool = False, parent=None):
        super().__init__(parent)
        self._muted = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(2)

        # Row 1: progress bar + time label
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self._progress = ProgressBar()
        self._progress.seeked.connect(self.seeked)
        self._time_label = QLabel('--:-- / --:--')
        self._time_label.setFixedWidth(110)
        row1.addWidget(self._progress, 1)
        row1.addWidget(self._time_label)
        outer.addLayout(row1)

        # Row 2: transport buttons + volume + speed
        row2 = QHBoxLayout()
        row2.setSpacing(4)

        self._btn_prev_frame = QPushButton('|<')
        self._btn_prev_frame.setToolTip('Previous frame (,)')
        self._btn_prev_frame.setFixedWidth(32)
        self._btn_prev_frame.clicked.connect(self.prev_frame_clicked)

        self._btn_play = QPushButton('Play')
        self._btn_play.setFixedWidth(48)
        self._btn_play.clicked.connect(self.play_clicked)

        self._btn_pause = QPushButton('Pause')
        self._btn_pause.setFixedWidth(54)
        self._btn_pause.clicked.connect(self.pause_clicked)

        self._btn_stop = QPushButton('Stop')
        self._btn_stop.setFixedWidth(48)
        self._btn_stop.clicked.connect(self.stop_clicked)

        self._btn_next_frame = QPushButton('>|')
        self._btn_next_frame.setToolTip('Next frame (.)')
        self._btn_next_frame.setFixedWidth(32)
        self._btn_next_frame.clicked.connect(self.next_frame_clicked)

        self._btn_save = QPushButton('Save Frame')
        self._btn_save.setToolTip('Save current frame to disk')
        self._btn_save.clicked.connect(self.save_frame_clicked)

        self._btn_log = QPushButton('Log')
        self._btn_log.setToolTip('Enable debug logging of seek / frame-step')
        self._btn_log.setFixedWidth(40)
        self._btn_log.setCheckable(True)
        self._btn_log.clicked.connect(self.log_toggled)

        self._btn_on_top = QPushButton('📌')
        self._btn_on_top.setToolTip('Always on top')
        self._btn_on_top.setFixedWidth(32)
        self._btn_on_top.setCheckable(True)
        self._btn_on_top.setChecked(initial_always_on_top)
        self._btn_on_top.clicked.connect(self.always_on_top_toggled)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        vol_label = QLabel('Vol:')
        self._vol_slider = QSlider(Qt.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(initial_volume)
        self._vol_slider.setFixedWidth(80)
        self._vol_slider.valueChanged.connect(self._on_volume_changed)

        self._btn_mute = QPushButton('Mute')
        self._btn_mute.setFixedWidth(50)
        self._btn_mute.setCheckable(True)
        self._btn_mute.clicked.connect(self._on_mute_clicked)

        speed_label = QLabel('Speed:')
        self._speed_combo = QComboBox()
        for label, _ in SPEEDS:
            self._speed_combo.addItem(label)
        self._speed_combo.setCurrentIndex(1)  # 1x default
        self._speed_combo.setFixedWidth(64)
        self._speed_combo.currentIndexChanged.connect(self._on_speed_changed)

        for w in (self._btn_prev_frame, self._btn_play, self._btn_pause,
                  self._btn_stop, self._btn_next_frame, self._btn_save,
                  self._btn_log, self._btn_on_top,
                  spacer, vol_label, self._vol_slider, self._btn_mute,
                  speed_label, self._speed_combo):
            row2.addWidget(w)

        outer.addLayout(row2)

    # ------------------------------------------------------------------ #
    # Public update API (called by MainWindow)
    # ------------------------------------------------------------------ #

    def update_position(self, ms: int, duration_ms: int):
        self._progress.set_duration_ms(duration_ms)
        self._progress.set_position_ms(ms)
        self._time_label.setText(f'{_fmt_ms(ms)} / {_fmt_ms(duration_ms)}')

    def reset(self):
        self._progress.set_duration_ms(0)
        self._progress.set_position_ms(0)
        self._time_label.setText('--:-- / --:--')

    # ------------------------------------------------------------------ #
    # Internal slots
    # ------------------------------------------------------------------ #

    def _on_volume_changed(self, v: int):
        self.volume_changed.emit(v)

    def _on_mute_clicked(self, checked: bool):
        self._muted = checked
        self._btn_mute.setText('Unmute' if checked else 'Mute')
        self.mute_toggled.emit()

    def _on_speed_changed(self, idx: int):
        _, rate = SPEEDS[idx]
        self.speed_changed.emit(rate)
