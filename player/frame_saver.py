import os

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtWidgets import QFileDialog

from player.debug_log import log


class FrameSaver(QObject):
    save_complete = pyqtSignal(str)    # final user path
    save_failed = pyqtSignal(str)      # error message

    def __init__(self, video_widget, parent=None):
        super().__init__(parent)
        self._vw = video_widget

    def save_frame(self, parent_widget):
        mpv = self._vw.get_mpv()
        if mpv is None or self._vw.position_ms() <= 0 and not self._vw.current_path:
            return

        path, _ = QFileDialog.getSaveFileName(
            parent_widget,
            'Save Frame',
            '',
            'PNG Image (*.png);;JPEG Image (*.jpg *.jpeg);;WebP Image (*.webp)'
        )
        if not path:
            return

        # 'video' captures the decoded source frame at full resolution without
        # OSD or window scaling — mpv picks the encoder from the file extension.
        try:
            mpv.command('screenshot-to-file', path, 'video')
        except Exception as e:
            log('screenshot error: %r' % e)
            self.save_failed.emit(str(e))
            return

        if os.path.exists(path):
            self.save_complete.emit(path)
        else:
            self.save_failed.emit('Screenshot was not written')
