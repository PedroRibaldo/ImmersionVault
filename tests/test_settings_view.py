import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from immersionvault.config import Settings  # noqa: E402
from immersionvault.ui.settings_view import SettingsView  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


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
