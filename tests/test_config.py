import json

from immersionvault.config import Settings, load_settings, save_settings


def test_missing_file_gives_defaults(tmp_path):
    s = load_settings(tmp_path / "settings.json")
    assert s == Settings()
    assert s.hotkey == "Ctrl+Shift+Space"
    assert s.voice_pref("es") == (None, "female")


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


def test_legacy_voice_fields_become_spanish_prefs(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"default_voice_region": "es-AR", "default_voice_gender": "male"}),
                    encoding="utf-8")
    s = load_settings(path)
    assert s.voice_prefs == {"es": {"region": "es-AR", "gender": "male"}}
    assert s.voice_pref("es") == ("es-AR", "male")
    assert s.voice_pref("it") == (None, "female")


def test_with_voice_pref_round_trips(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings().with_voice_pref("en", "en-GB", "male").with_voice_pref("es", "es-ES", "female")
    save_settings(path, s)
    loaded = load_settings(path)
    assert loaded == s
    assert loaded.voice_pref("en") == ("en-GB", "male")
    assert "default_voice_region" not in path.read_text(encoding="utf-8")


def test_malformed_voice_prefs_are_dropped(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"voice_prefs": "nope"}), encoding="utf-8")
    assert load_settings(path).voice_prefs == {}
