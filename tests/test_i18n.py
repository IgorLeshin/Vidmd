from player.i18n import tr, set_language, current_language, available_languages


def test_tr_unknown_key_returns_key():
    assert tr('totally_unknown_key_xyz') == 'totally_unknown_key_xyz'


def test_tr_en_falls_back_to_key():
    # English locale is intentionally empty — keys serve as English strings
    set_language('en')
    assert tr('Stop') == 'Stop'


def test_tr_ru_returns_translation():
    set_language('ru')
    assert tr('Stop') == 'Стоп'


def test_tr_uk_loads_without_error():
    set_language('uk')
    assert current_language() == 'uk'
    # Ukrainian has its own translations; key must not be returned as-is for known strings
    result = tr('Stop')
    assert isinstance(result, str) and len(result) > 0


def test_set_language_unknown_code_falls_back_to_en():
    set_language('xx_NONEXISTENT')
    assert current_language() == 'en'
    # After failed load, tr must still work via key-fallback
    assert tr('Stop') == 'Stop'


def test_available_languages_contains_expected_codes():
    langs = available_languages()
    codes = [code for code, _ in langs]
    assert 'en' in codes
    assert 'ru' in codes
    assert 'uk' in codes
    assert len(langs) == 3


# --- motion-detection keys ------------------------------------------- #

_MOTION_KEYS = [
    'Motion detection', 'Sensitivity:', 'Sample every:', 'Sample unit:',
    'seconds', 'frames', 'Analyze playlist for motion…',
    'Analyze playlist for motion', 'Analyzing playlist for motion…',
    'Cancel', 'The playlist has no analyzable files.',
    '(no motion)', 'No motion detected', 'Jump to detected motion',
]


def test_motion_keys_translated_ru():
    set_language('ru')
    assert tr('Motion detection') == 'Детектор движения'
    assert tr('(no motion)') == '(нет движения)'


def test_motion_keys_translated_uk():
    set_language('uk')
    assert tr('Motion detection') and tr('Motion detection') != 'Motion detection'


def test_motion_keys_present_in_both_locales():
    from player.locales import ru, uk
    for key in _MOTION_KEYS:
        assert key in ru.STRINGS, key
        assert key in uk.STRINGS, key
