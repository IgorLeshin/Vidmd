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

    # Ensure libmpv-2.dll is findable on Python 3.8+ (os.add_dll_directory).
    # It ships in the project's lib/ folder; fall back to a system mpv install.
    # sys.frozen is set by PyInstaller; sys._MEIPASS is the _internal/ folder
    # where binaries are extracted (PyInstaller 6+), not the .exe directory.
    if getattr(sys, 'frozen', False):
        _base_dir = sys._MEIPASS
    else:
        _base_dir = os.path.dirname(os.path.abspath(__file__))
    _lib_dir = os.path.join(_base_dir, 'lib')
    for _d in (_lib_dir, r'C:\Program Files\mpv'):
        if os.path.isdir(_d):
            os.add_dll_directory(_d)
            os.environ['PATH'] = _d + os.pathsep + os.environ.get('PATH', '')

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

from player.version import APP_NAME, __version__
from player.settings import AppSettings
from player import i18n
from player.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)

    i18n.set_language(AppSettings().language())

    window = MainWindow()
    window.show()

    # Window flags (always-on-top) require a valid HWND, so apply after show().
    # The mpv render context is created lazily in VideoWidget.initializeGL().
    window.restore_window_flags()

    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
