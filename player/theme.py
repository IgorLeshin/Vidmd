import winreg

from PyQt5.QtGui import QPalette, QColor
from PyQt5.QtWidgets import QApplication, QStyleFactory


THEME_AUTO = 'auto'
THEME_DARK = 'dark'
THEME_LIGHT = 'light'


def get_themes() -> list:
    """Return [(code, label), ...] with translated labels. Called at dialog build time."""
    from player.i18n import tr
    return [
        (THEME_AUTO, tr('Auto (system)')),
        (THEME_DARK,  tr('Dark')),
        (THEME_LIGHT, tr('Light')),
    ]


def _is_windows_dark_mode() -> bool:
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize',
        )
        value, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
        winreg.CloseKey(key)
        return value == 0
    except Exception:
        return False


def _dark_palette() -> QPalette:
    p = QPalette()
    window  = QColor(45,  45,  48)
    base    = QColor(30,  30,  32)
    mid     = QColor(62,  62,  66)
    light   = QColor(80,  80,  85)
    text    = QColor(220, 220, 220)
    white   = QColor(255, 255, 255)
    accent  = QColor(42,  130, 218)
    dim     = QColor(110, 110, 115)
    link    = QColor(100, 160, 255)

    p.setColor(QPalette.Window,          window)
    p.setColor(QPalette.WindowText,      text)
    p.setColor(QPalette.Base,            base)
    p.setColor(QPalette.AlternateBase,   window)
    p.setColor(QPalette.ToolTipBase,     QColor(55, 55, 58))
    p.setColor(QPalette.ToolTipText,     text)
    p.setColor(QPalette.Text,            text)
    p.setColor(QPalette.Button,          mid)
    p.setColor(QPalette.ButtonText,      text)
    p.setColor(QPalette.BrightText,      white)
    p.setColor(QPalette.Link,            link)
    p.setColor(QPalette.Highlight,       accent)
    p.setColor(QPalette.HighlightedText, white)
    p.setColor(QPalette.Dark,            QColor(20, 20, 22))
    p.setColor(QPalette.Mid,             mid)
    p.setColor(QPalette.Light,           light)
    p.setColor(QPalette.Shadow,          QColor(10, 10, 10))

    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        p.setColor(QPalette.Disabled, role, dim)

    return p


def resolve(preference: str) -> str:
    """Resolve 'auto' to 'dark' or 'light' based on the OS setting."""
    if preference == THEME_AUTO:
        return THEME_DARK if _is_windows_dark_mode() else THEME_LIGHT
    return preference


def apply(app: QApplication, preference: str):
    """Apply the chosen theme to the entire application."""
    theme = resolve(preference)
    app.setStyle('Fusion')
    if theme == THEME_DARK:
        app.setPalette(_dark_palette())
    else:
        app.setPalette(QStyleFactory.create('Fusion').standardPalette())
