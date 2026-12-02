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


from immersionvault.hotkey import validate_open_existing_key  # noqa: E402


@pytest.mark.parametrize("key", ["Ctrl+O", "Alt+E", "F2", "Ctrl+Shift+O", "Shift+F12"])
def test_open_existing_key_valid(key):
    assert validate_open_existing_key(key, "Ctrl+Shift+Space") is None


def test_open_existing_key_empty():
    assert validate_open_existing_key("  ", "Ctrl+Shift+Space") == "Choose a key for 'Open existing card'."


@pytest.mark.parametrize("key", ["Return", "Enter", "Esc", "Ctrl+Return", "Shift+Esc"])
def test_open_existing_key_capture_window_keys(key):
    assert validate_open_existing_key(key, "Ctrl+Shift+Space") == \
        "That key is already used by the capture window."


@pytest.mark.parametrize("key", ["O", "Shift+O", "Space", "F13"])
def test_open_existing_key_needs_ctrl_alt_or_function_key(key):
    assert validate_open_existing_key(key, "Ctrl+Shift+Space") == \
        "Use Ctrl or Alt with a letter or number, or a function key (F1–F12)."


def test_open_existing_key_same_as_capture_hotkey():
    assert validate_open_existing_key("shift+ctrl+space", "Ctrl+Shift+Space") == \
        "That is already your capture hotkey."
