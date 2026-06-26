import pytest
import player.i18n as _i18n_mod


@pytest.fixture(autouse=True)
def reset_i18n():
    """Reset i18n global state after every test so tests don't bleed into each other."""
    yield
    _i18n_mod._current = {}
    _i18n_mod._current_code = 'en'
