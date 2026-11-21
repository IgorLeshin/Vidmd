from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QDialogButtonBox, QFrame, QSizePolicy,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from player.version import __version__, APP_NAME, GITHUB_URL
from player.i18n import tr


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('About Vidmd'))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setMinimumWidth(380)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # — Title block —
        title_lbl = QLabel(APP_NAME)
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_lbl.setFont(title_font)
        title_lbl.setAlignment(Qt.AlignCenter)

        ver_lbl = QLabel(f'Version {__version__}')
        ver_lbl.setAlignment(Qt.AlignCenter)

        desc_lbl = QLabel(tr('A lightweight video player for Windows.'))
        desc_lbl.setAlignment(Qt.AlignCenter)
        desc_lbl.setWordWrap(True)

        root.addWidget(title_lbl)
        root.addWidget(ver_lbl)
        root.addWidget(desc_lbl)

        root.addWidget(_hline())

        # — Author / license block —
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)

        copyright_year = '2026'
        info_layout.addWidget(
            _info_row(tr('License:'), 'GPL-3.0')
        )
        info_layout.addWidget(
            _info_row(tr('Copyright'), f'© {copyright_year}  Igor Leshin')
        )

        github_lbl = QLabel(
            f'{tr("GitHub:")} <a href="{GITHUB_URL}">{GITHUB_URL}</a>'
        )
        github_lbl.setOpenExternalLinks(True)
        github_lbl.setTextInteractionFlags(Qt.TextBrowserInteraction)
        info_layout.addWidget(github_lbl)

        root.addLayout(info_layout)

        root.addWidget(_hline())

        # — Built with block —
        built_header = QLabel(tr('Built with:'))
        built_header.setStyleSheet('font-weight: bold;')
        root.addWidget(built_header)

        built_lbl = QLabel('  •  Python 3\n  •  PyQt5\n  •  libmpv (mpv project)')
        built_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(built_lbl)

        # — Close button —
        btn_box = QDialogButtonBox(QDialogButtonBox.Close)
        btn_box.rejected.connect(self.reject)
        # re-label "Close" through translation
        btn_box.button(QDialogButtonBox.Close).setText(tr('Close'))
        root.addWidget(btn_box)


def _hline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setFrameShadow(QFrame.Sunken)
    return line


def _info_row(label: str, value: str) -> QLabel:
    lbl = QLabel(f'<b>{label}</b>  {value}')
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl
