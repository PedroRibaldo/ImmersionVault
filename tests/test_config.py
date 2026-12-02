import json

from immersionvault.config import Settings, load_settings, save_settings


def test_missing_file_gives_defaults(tmp_path):
    s = load_settings(tmp_path / "settings.json")
    assert s == Settings()
    assert s.hotkey == "Ctrl+Shift+Space"
    assert s.voice_pref("es") == (None, "female")


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(gemini_api_key="abc", hotkey="Ctrl+Alt+W")
    save_settings(path, s)
    assert load_settings(path) == s


def test_legacy_last_source_is_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"hotkey": "Ctrl+Alt+W", "last_source": "Élite S1"}), encoding="utf-8")
    s = load_settings(path)
    assert s.hotkey == "Ctrl+Alt+W" and not hasattr(s, "last_source")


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


import sys  # noqa: E402

import pytest  # noqa: E402

from immersionvault import config, secrets_store  # noqa: E402

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


@windows_only
def test_key_is_encrypted_on_disk(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(path, Settings(gemini_api_key="AIza-123"))
    text = path.read_text(encoding="utf-8")
    assert "AIza-123" not in text and config.PROTECTED_KEY_FIELD in text
    assert '"gemini_api_key"' not in text
    assert load_settings(path).gemini_api_key == "AIza-123"


@windows_only
def test_plaintext_key_is_migrated_on_load(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"gemini_api_key": "AIza-123", "hotkey": "Ctrl+Alt+V"}),
                    encoding="utf-8")
    s = load_settings(path)
    assert s.gemini_api_key == "AIza-123" and s.hotkey == "Ctrl+Alt+V"
    assert "AIza-123" not in path.read_text(encoding="utf-8")


def test_undecryptable_key_becomes_empty(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({config.PROTECTED_KEY_FIELD: "bm9wZQ=="}), encoding="utf-8")
    assert load_settings(path).gemini_api_key == ""


def test_plaintext_fallback_when_dpapi_unavailable(tmp_path, monkeypatch):
    def fail(_text):
        raise secrets_store.SecretError("no DPAPI")
    monkeypatch.setattr(secrets_store, "protect", fail)
    path = tmp_path / "settings.json"
    save_settings(path, Settings(gemini_api_key="k"))
    assert json.loads(path.read_text(encoding="utf-8"))["gemini_api_key"] == "k"


def test_open_existing_key_default_and_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"hotkey": "Ctrl+Alt+W"}), encoding="utf-8")
    assert load_settings(path).open_existing_key == "Ctrl+O"
    s = Settings(open_existing_key="Alt+E")
    save_settings(path, s)
    assert load_settings(path).open_existing_key == "Alt+E"
