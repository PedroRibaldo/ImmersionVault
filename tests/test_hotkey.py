import pytest

from immersionvault.hotkey import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, parse_hotkey


def test_default_hotkey():
    assert parse_hotkey("Ctrl+Shift+Space") == (MOD_CONTROL | MOD_SHIFT, 0x20)


def test_letters_digits_and_function_keys():
    assert parse_hotkey("Ctrl+Alt+V") == (MOD_CONTROL | MOD_ALT, ord("V"))
    assert parse_hotkey("Win+1") == (MOD_WIN, ord("1"))
    assert parse_hotkey("Shift+F9") == (MOD_SHIFT, 0x78)


def test_case_insensitive_and_qt_names():
    assert parse_hotkey("ctrl+meta+pgdown") == (MOD_CONTROL | MOD_WIN, 0x22)


@pytest.mark.parametrize("bad", ["", "Space", "Ctrl+", "Hyper+X", "Ctrl+Shift+Ç"])
def test_invalid_hotkeys(bad):
    with pytest.raises(ValueError):
        parse_hotkey(bad)
