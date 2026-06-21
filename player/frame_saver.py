import os
import tempfile

import vlc
from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QFileDialog


class FrameSaver(QObject):
    snapshot_ready = pyqtSignal(str)   # temp_path (VLC thread → Qt main thread)
    save_complete = pyqtSignal(str)    # final user path
    save_failed = pyqtSignal(str)      # error message

    def __init__(self, player, event_manager, parent=None):
        super().__init__(parent)
        self._player = player
        self._pending = None  # (user_path, qt_fmt, temp_path)

        event_manager.event_attach(
            vlc.EventType.MediaPlayerSnapshotTaken,
            self._vlc_snapshot_cb
        )
        self.snapshot_ready.connect(self._on_snapshot_ready)

    def save_frame(self, parent_widget):
        t = self._player.get_time()
        if t < 0:
            return

        path, _ = QFileDialog.getSaveFileName(
            parent_widget,
            'Save Frame',
            '',
            'PNG Image (*.png);;JPEG Image (*.jpg *.jpeg);;BMP Image (*.bmp)'
        )
        if not path:
            return

        ext = os.path.splitext(path)[1].lower()
        fmt_map = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.bmp': 'BMP'}
        qt_fmt = fmt_map.get(ext, 'PNG')

        temp_path = tempfile.mktemp(suffix='.png')
        self._pending = (path, qt_fmt, temp_path)
        self._player.video_take_snapshot(0, temp_path, 0, 0)

    # Runs on VLC internal thread — only emit, never call VLC functions
    def _vlc_snapshot_cb(self, event):
        if self._pending:
            self.snapshot_ready.emit(self._pending[2])

    # Runs on Qt main thread
    def _on_snapshot_ready(self, temp_path: str):
        if not self._pending:
            return
        user_path, qt_fmt, _ = self._pending
        self._pending = None

        img = QImage()
        if img.load(temp_path):
            if img.save(user_path, qt_fmt):
                self.save_complete.emit(user_path)
            else:
                self.save_failed.emit(f'Could not write {user_path}')
        else:
            self.save_failed.emit(f'Could not load snapshot from {temp_path}')

        try:
            os.unlink(temp_path)
        except OSError:
            pass
