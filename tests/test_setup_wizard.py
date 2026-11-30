import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from immersionvault.config import Settings  # noqa: E402
from immersionvault.enrichment import gemini  # noqa: E402
from immersionvault.ui.setup_wizard import SetupWizard, default_target, guess_native  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def no_check(key, model):
    return None


def test_guess_native_from_locale():
    assert guess_native("pt_BR") == "pt-BR"
    assert guess_native("pt_PT") == "pt-BR"
    assert guess_native("de_AT") == "de"
    assert guess_native("en_US") == "en"
    assert guess_native("ja_JP") == "en"


def test_default_target_avoids_own_language():
    assert default_target("pt-BR") == "es"
    assert default_target("es") == "en"


def test_same_language_blocks_next(app):
    w = SetupWizard(Settings(native_language="en", target_language="it"), check_key=no_check)
    assert w.languages.isComplete()
    w.languages.target.setCurrentIndex(w.languages.target.findData("en"))
    assert not w.languages.isComplete() and w.languages.warning.text()


def test_key_test_success_failure_and_empty(app):
    calls = []

    def fake(key, model):
        calls.append(key)
        if key == "bad":
            raise gemini.AuthError("rejected")
    w = SetupWizard(Settings(), check_key=fake)
    w.key_page.key.setText("good")
    assert w.key_page.test_key()
    w.key_page.key.setText("bad")
    assert not w.key_page.test_key() and "rejected" in w.key_page.status.text()
    w.key_page.key.setText("")
    assert not w.key_page.test_key()
    assert calls == ["good", "bad"]


def test_result_settings_collects_every_page(app):
    w = SetupWizard(Settings(native_language="pt-BR", target_language="es"), check_key=no_check)
    w.languages.native.setCurrentIndex(w.languages.native.findData("de"))
    w.languages.target.setCurrentIndex(w.languages.target.findData("en"))
    w.key_page.key.setText("  k123 ")
    w.voice.set_target("en")
    w.voice.region.setCurrentIndex(w.voice.region.findData("en-GB"))
    w.voice.hotkey.setKeySequence(QKeySequence("Ctrl+Alt+K"))
    s = w.result_settings()
    assert (s.native_language, s.target_language, s.gemini_api_key, s.hotkey) == \
        ("de", "en", "k123", "Ctrl+Alt+K")
    assert s.voice_pref("en") == ("en-GB", "female")


def test_invalid_hotkey_blocks_finish(app):
    w = SetupWizard(Settings(), check_key=no_check)
    w.voice.hotkey.setKeySequence(QKeySequence("K"))
    assert not w.voice.validatePage() and "Hotkey" in w.voice.error.text()
