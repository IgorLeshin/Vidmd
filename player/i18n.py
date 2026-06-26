import importlib

_current: dict = {}
_current_code: str = 'en'

_AVAILABLE = [
    ('en', 'English'),
    ('ru', 'Русский'),
    ('uk', 'Українська'),
]


def available_languages() -> list:
    """Return [(code, native_name), ...] for all available locales."""
    return list(_AVAILABLE)


def set_language(code: str) -> None:
    global _current, _current_code
    try:
        mod = importlib.import_module(f'player.locales.{code}')
        _current = mod.STRINGS
        _current_code = code
    except (ImportError, AttributeError):
        _current = {}
        _current_code = 'en'


def current_language() -> str:
    return _current_code


def tr(key: str) -> str:
    """Return translation for key; fall back to the key itself (English)."""
    return _current.get(key, key)
