import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


from immersionvault.config import Settings  # noqa: E402
from immersionvault.ui.settings_view import SettingsView  # noqa: E402



def test_native_choice_and_voice_saved_per_language(app):
    saved = []
    s = Settings(target_language="es").with_voice_pref("en", "en-GB", "male")
    view = SettingsView(s, on_save=lambda new: saved.append(new) or None)
    view.native.setCurrentIndex(view.native.findData("de"))
    view.set_language("en")
    assert view.region.currentData() == "en-GB" and view.gender.currentData() == "male"
    view.region.setCurrentIndex(view.region.findData("en-AU"))
    view._save()
    new = saved[-1]
    assert new.native_language == "de"
    assert new.voice_pref("en") == ("en-AU", "male")


from PySide6.QtGui import QKeySequence  # noqa: E402


def test_open_existing_key_loaded_and_saved(app):
    saved = []
    view = SettingsView(Settings(), on_save=lambda new: saved.append(new) or None)
    assert view.open_existing_key.keySequence().toString() == "Ctrl+O"
    view.open_existing_key.setKeySequence(QKeySequence("Alt+E"))
    view._save()
    assert saved[-1].open_existing_key == "Alt+E"
