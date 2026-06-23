import os
import sys
import ctypes

# Per-Monitor DPI awareness — must be set before QApplication is created.
# Without this VLC renders at ~67% on 150% DPI displays (2K/4K), then Windows
# upscales the HWND → blurry video.
if sys.platform == 'win32':
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

    # Ensure libvlc.dll is findable on Python 3.8+ (os.add_dll_directory)
    _vlc_dir = r'C:\Program Files\VideoLAN\VLC'
    if os.path.isdir(_vlc_dir):
        os.add_dll_directory(_vlc_dir)

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

from player.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Vidmd')
    app.setOrganizationName('Vidmd')

    window = MainWindow()
    window.show()

    # attach_vlc() and window flags must be applied after show() — valid HWND required
    window.video_widget.attach_vlc()
    window.restore_window_flags()

    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
