import player.theme as theme


def test_resolve_dark_returns_dark(monkeypatch):
    monkeypatch.setattr(theme, '_is_windows_dark_mode', lambda: False)
    assert theme.resolve('dark') == 'dark'


def test_resolve_light_returns_light(monkeypatch):
    monkeypatch.setattr(theme, '_is_windows_dark_mode', lambda: False)
    assert theme.resolve('light') == 'light'


def test_resolve_auto_dark_mode(monkeypatch):
    monkeypatch.setattr(theme, '_is_windows_dark_mode', lambda: True)
    assert theme.resolve('auto') == 'dark'


def test_resolve_auto_light_mode(monkeypatch):
    monkeypatch.setattr(theme, '_is_windows_dark_mode', lambda: False)
    assert theme.resolve('auto') == 'light'


def test_resolve_dark_never_calls_registry(monkeypatch):
    called = []
    monkeypatch.setattr(theme, '_is_windows_dark_mode', lambda: called.append(1) or True)
    theme.resolve('dark')
    assert called == [], 'registry should not be read when theme is explicit'
