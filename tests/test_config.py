import json

from immersionvault.config import Settings, load_settings, save_settings


def test_missing_file_gives_defaults(tmp_path):
    s = load_settings(tmp_path / "settings.json")
    assert s == Settings()
    assert s.hotkey == "Ctrl+Shift+Space"
    assert s.default_voice_region == "es-MX"


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(gemini_api_key="abc", last_source="Élite S1")
    save_settings(path, s)
    assert load_settings(path) == s


def test_unknown_keys_ignored_and_missing_keys_defaulted(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"hotkey": "Ctrl+Alt+V", "bogus": 1}), encoding="utf-8")
    s = load_settings(path)
    assert s.hotkey == "Ctrl+Alt+V"
    assert s.gemini_api_key == ""


def test_corrupt_file_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_settings(path) == Settings()
