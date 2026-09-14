from PyQt5.QtCore import pyqtSignal, Qt
from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QSlider, QComboBox, QSizePolicy,
    QApplication, QStyle,
)

from player.progress_bar import ProgressBar
from player.i18n import tr


def _fmt_ms(ms: int) -> str:
    if ms < 0:
        return '--:--'
    s = ms // 1000
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


class ControlBar(QWidget):
    play_pause_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    seek_backward_clicked = pyqtSignal()
    seek_forward_clicked = pyqtSignal()
    prev_frame_clicked = pyqtSignal()
    next_frame_clicked = pyqtSignal()
    seeked = pyqtSignal(int)       # ms
    volume_changed = pyqtSignal(int)
    mute_toggled = pyqtSignal()
    speed_changed = pyqtSignal(float)
    frame_walk_fwd = pyqtSignal(bool)
    frame_walk_bwd = pyqtSignal(bool)
    frame_interval_changed = pyqtSignal(float)  # ms
    loop_toggled = pyqtSignal(bool)
    marker_a_clicked = pyqtSignal()
    marker_b_clicked = pyqtSignal()
    jump_to_motion_clicked = pyqtSignal()

    def __init__(self, initial_volume: int = 80,
                 initial_speeds=None, initial_frame_intervals=None, parent=None):
        super().__init__(parent)
        self._muted = False
        self._speeds = list(initial_speeds) if initial_speeds else [('1x', 1.0)]
        self._fw_intervals = list(initial_frame_intervals) if initial_frame_intervals else [('2 fps', 500.0)]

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

        # Row 2: transport + frame walk + volume + speed
        row2 = QHBoxLayout()
        row2.setSpacing(4)

        def _tbtn(symbol, tooltip, width):
            b = QPushButton(symbol)
            b.setToolTip(tooltip)
            b.setFixedWidth(width)
            return b

        # Block 1: seek + transport + loop
        self._btn_seek_bwd = _tbtn('⏪', tr('Seek backward (←)'), 36)
        self._btn_seek_bwd.clicked.connect(self.seek_backward_clicked)

        self._btn_play_pause = _tbtn('▶', tr('Play / Pause (Space)'), 44)
        self._btn_play_pause.clicked.connect(self.play_pause_clicked)

        self._btn_stop = _tbtn('⏹', tr('Stop'), 36)
        self._btn_stop.clicked.connect(self.stop_clicked)

        self._btn_seek_fwd = _tbtn('⏩', tr('Seek forward (→)'), 36)
        self._btn_seek_fwd.clicked.connect(self.seek_forward_clicked)

        self._btn_loop = QPushButton('↺')
        self._btn_loop.setToolTip(tr('Loop playback'))
        self._btn_loop.setFixedWidth(32)
        self._btn_loop.setCheckable(True)
        self._btn_loop.clicked.connect(lambda checked: self.loop_toggled.emit(checked))

        # Block 2: frame navigation
        fw_label = QLabel(tr('Frame:'))

        self._btn_prev_frame = _tbtn('⏮', tr('Previous frame (,)'), 30)
        self._btn_prev_frame.clicked.connect(self.prev_frame_clicked)

        self._btn_fw_bwd = QPushButton('◀◀')
        self._btn_fw_bwd.setToolTip(tr('Auto-walk backward'))
        self._btn_fw_bwd.setFixedWidth(36)
        self._btn_fw_bwd.setCheckable(True)

        self._fw_combo = QComboBox()
        self._fw_combo.setFixedWidth(85)
        self._fw_combo.currentIndexChanged.connect(self._on_fw_interval_changed)
        self._populate_fw_combo()

        self._btn_fw_fwd = QPushButton('▶▶')
        self._btn_fw_fwd.setToolTip(tr('Auto-walk forward'))
        self._btn_fw_fwd.setFixedWidth(36)
        self._btn_fw_fwd.setCheckable(True)

        self._btn_next_frame = _tbtn('⏭', tr('Next frame (.)'), 30)
        self._btn_next_frame.clicked.connect(self.next_frame_clicked)

        # Connect after both auto-walk buttons are created so mutual exclusion works
        self._btn_fw_bwd.clicked.connect(self._on_fw_bwd_clicked)
        self._btn_fw_fwd.clicked.connect(self._on_fw_fwd_clicked)

        # Block 3: AB markers
        self._btn_marker_a = QPushButton('A')
        self._btn_marker_a.setToolTip(tr('Set/clear marker A  ( [ )'))
        self._btn_marker_a.setFixedWidth(28)
        self._btn_marker_a.setCheckable(True)
        self._btn_marker_a.clicked.connect(self.marker_a_clicked)

        self._btn_marker_b = QPushButton('B')
        self._btn_marker_b.setToolTip(tr('Set/clear marker B  ( ] )'))
        self._btn_marker_b.setFixedWidth(28)
        self._btn_marker_b.setCheckable(True)
        self._btn_marker_b.clicked.connect(self.marker_b_clicked)

        self._btn_jump_motion = QPushButton('🎯')
        self._btn_jump_motion.setToolTip(tr('Jump to detected motion'))
        self._btn_jump_motion.setFixedWidth(28)
        self._btn_jump_motion.setEnabled(False)
        self._btn_jump_motion.setVisible(False)
        self._btn_jump_motion.clicked.connect(self.jump_to_motion_clicked)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        vol_label = QLabel(tr('Vol:'))
        self._vol_slider = QSlider(Qt.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(initial_volume)
        self._vol_slider.setFixedWidth(80)
        self._vol_slider.valueChanged.connect(self._on_volume_changed)

        self._btn_mute = QPushButton()
        self._btn_mute.setFixedWidth(32)
        self._btn_mute.setCheckable(True)
        self._btn_mute.clicked.connect(self._on_mute_clicked)
        self._update_mute_icon(False)

        speed_label = QLabel(tr('Speed:'))
        self._speed_combo = QComboBox()
        self._speed_combo.setFixedWidth(68)
        self._speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        self._populate_speed_combo(keep_speed=1.0)

        # Block 1
        row2.addWidget(self._btn_seek_bwd)
        row2.addWidget(self._btn_play_pause)
        row2.addWidget(self._btn_stop)
        row2.addWidget(self._btn_seek_fwd)
        row2.addSpacing(8)
        row2.addWidget(self._btn_loop)
        row2.addSpacing(12)
        # Block 2
        row2.addWidget(fw_label)
        row2.addWidget(self._btn_prev_frame)
        row2.addWidget(self._btn_fw_bwd)
        row2.addWidget(self._fw_combo)
        row2.addWidget(self._btn_fw_fwd)
        row2.addWidget(self._btn_next_frame)
        row2.addSpacing(12)
        # Block 3
        row2.addWidget(self._btn_marker_a)
        row2.addWidget(self._btn_marker_b)
        row2.addWidget(self._btn_jump_motion)
        row2.addWidget(spacer)
        row2.addWidget(vol_label)
        row2.addWidget(self._vol_slider)
        row2.addWidget(self._btn_mute)
        row2.addWidget(speed_label)
        row2.addWidget(self._speed_combo)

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

    def set_playing_state(self, is_playing: bool):
        self._btn_play_pause.setText('⏸' if is_playing else '▶')

    def set_speeds(self, speeds):
        current = self._current_speed()
        self._speeds = list(speeds)
        self._populate_speed_combo(keep_speed=current)

    def set_frame_intervals(self, intervals):
        current = self.current_frame_interval_ms()
        self._fw_intervals = list(intervals)
        self._populate_fw_combo(keep_ms=current)

    def reset_frame_walk(self):
        """Stop frame walk visually without emitting signals (called by MainWindow)."""
        self._btn_fw_fwd.blockSignals(True)
        self._btn_fw_bwd.blockSignals(True)
        self._btn_fw_fwd.setChecked(False)
        self._btn_fw_bwd.setChecked(False)
        self._btn_fw_fwd.blockSignals(False)
        self._btn_fw_bwd.blockSignals(False)

    def set_loop_state(self, on: bool):
        self._btn_loop.blockSignals(True)
        self._btn_loop.setChecked(on)
        self._btn_loop.blockSignals(False)

    def set_marker_a_state(self, on: bool):
        self._btn_marker_a.blockSignals(True)
        self._btn_marker_a.setChecked(on)
        self._btn_marker_a.blockSignals(False)

    def set_marker_b_state(self, on: bool):
        self._btn_marker_b.blockSignals(True)
        self._btn_marker_b.setChecked(on)
        self._btn_marker_b.blockSignals(False)

    def set_jump_to_motion_enabled(self, enabled: bool):
        self._btn_jump_motion.setEnabled(enabled)

    def set_jump_to_motion_visible(self, visible: bool):
        self._btn_jump_motion.setVisible(visible)

    def update_markers(self, a_ms: 'int | None', b_ms: 'int | None'):
        self._progress.set_markers(a_ms, b_ms)

    def current_frame_interval_ms(self) -> float:
        idx = self._fw_combo.currentIndex()
        if 0 <= idx < len(self._fw_intervals):
            return self._fw_intervals[idx][1]
        return 500.0

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _current_speed(self) -> float:
        idx = self._speed_combo.currentIndex()
        if 0 <= idx < len(self._speeds):
            return self._speeds[idx][1]
        return 1.0

    def _populate_speed_combo(self, keep_speed: float = 1.0):
        self._speed_combo.blockSignals(True)
        self._speed_combo.clear()
        best_idx = 0
        best_diff = float('inf')
        for i, (label, val) in enumerate(self._speeds):
            self._speed_combo.addItem(label)
            diff = abs(val - keep_speed)
            if diff < best_diff:
                best_diff = diff
                best_idx = i
        self._speed_combo.setCurrentIndex(best_idx)
        self._speed_combo.blockSignals(False)
        if self._speeds:
            self.speed_changed.emit(self._speeds[best_idx][1])

    def _populate_fw_combo(self, keep_ms: float = None):
        if keep_ms is None:
            keep_ms = 500.0
        self._fw_combo.blockSignals(True)
        self._fw_combo.clear()
        best_idx = 0
        best_diff = float('inf')
        for i, (label, ms) in enumerate(self._fw_intervals):
            self._fw_combo.addItem(label)
            diff = abs(ms - keep_ms)
            if diff < best_diff:
                best_diff = diff
                best_idx = i
        self._fw_combo.setCurrentIndex(best_idx)
        self._fw_combo.blockSignals(False)
        if self._fw_intervals:
            self.frame_interval_changed.emit(self._fw_intervals[best_idx][1])

    # ------------------------------------------------------------------ #
    # Internal slots
    # ------------------------------------------------------------------ #

    def _on_fw_fwd_clicked(self, checked: bool):
        if checked:
            self._btn_fw_bwd.blockSignals(True)
            self._btn_fw_bwd.setChecked(False)
            self._btn_fw_bwd.blockSignals(False)
        self.frame_walk_fwd.emit(checked)

    def _on_fw_bwd_clicked(self, checked: bool):
        if checked:
            self._btn_fw_fwd.blockSignals(True)
            self._btn_fw_fwd.setChecked(False)
            self._btn_fw_fwd.blockSignals(False)
        self.frame_walk_bwd.emit(checked)

    def _on_fw_interval_changed(self, idx: int):
        if 0 <= idx < len(self._fw_intervals):
            self.frame_interval_changed.emit(self._fw_intervals[idx][1])

    def _on_volume_changed(self, v: int):
        self.volume_changed.emit(v)

    def _on_mute_clicked(self, checked: bool):
        self._muted = checked
        self._update_mute_icon(checked)
        self.mute_toggled.emit()

    def _update_mute_icon(self, muted: bool):
        sp = QStyle.SP_MediaVolumeMuted if muted else QStyle.SP_MediaVolume
        self._btn_mute.setIcon(QApplication.style().standardIcon(sp))
        self._btn_mute.setToolTip(tr('Unmute') if muted else tr('Mute'))

    def _on_speed_changed(self, idx: int):
        if 0 <= idx < len(self._speeds):
            _, rate = self._speeds[idx]
            self.speed_changed.emit(rate)
