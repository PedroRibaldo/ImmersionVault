"""First-run setup: languages -> Gemini key -> hotkey & voice. Every page can be skipped."""
from __future__ import annotations

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QKeySequenceEdit, QLineEdit, QPushButton,
    QVBoxLayout, QWizard, QWizardPage,
)

from immersionvault.config import Settings
from immersionvault.enrichment import gemini
from immersionvault.hotkey import parse_hotkey
from immersionvault.languages import NATIVES, TARGETS, regions, resolve_region, valid_pair
from immersionvault.ui.theme import ACCENT, ERROR, MUTED, form_label, label, make_form

KEY_URL = "https://aistudio.google.com/apikey"
PRIVACY_NOTE = ("Words and sentences you capture are sent to Google Gemini. On the free tier "
                "Google may use them to improve its products.")


def guess_native(locale_name: str) -> str:
    """Map a Qt locale name ('pt_BR', 'de_AT') to a supported native language, else English."""
    code = locale_name.replace("_", "-")
    if code in NATIVES:
        return code
    base = code.split("-")[0].lower()
    if base == "pt":
        return "pt-BR"
    return base if base in NATIVES else "en"


def default_target(native_code: str) -> str:
    return next(code for code in TARGETS if valid_pair(native_code, code))


class LanguagesPage(QWizardPage):
    def __init__(self, settings: Settings):
        super().__init__()
        self.setTitle("Which languages?")
        self.setSubTitle("You can switch the language you're learning any time from the sidebar.")
        self.native = QComboBox()
        for code, lang in NATIVES.items():
            self.native.addItem(lang.name, code)
        self.target = QComboBox()
        for code, lang in TARGETS.items():
            self.target.addItem(lang.name, code)
        self.native.setCurrentIndex(max(self.native.findData(settings.native_language), 0))
        self.target.setCurrentIndex(max(self.target.findData(settings.target_language), 0))
        self.warning = label("", "errorText")
        form = make_form()
        form.addRow(form_label("I speak"), self.native)
        form.addRow(form_label("I'm learning"), self.target)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.warning)
        layout.addStretch(1)
        self.native.currentIndexChanged.connect(self._changed)
        self.target.currentIndexChanged.connect(self._changed)
        self._changed()

    def _changed(self, *_args) -> None:
        self.warning.setText("" if self.isComplete() else
                             "Pick a language to learn that isn't your own.")
        self.completeChanged.emit()

    def isComplete(self) -> bool:  # noqa: N802 (Qt override)
        return valid_pair(self.native.currentData(), self.target.currentData())


class KeyPage(QWizardPage):
    def __init__(self, settings: Settings, check_key: Callable[[str, str], None]):
        super().__init__()
        self.setTitle("Free Gemini API key")
        self.setSubTitle("Gemini writes the meanings, grammar notes and examples. "
                         "You can skip this and add the key later in Settings.")
        self._check_key = check_key
        self._model = settings.gemini_model
        steps = label("1. Click <b>Get a free key</b> and sign in with a Google account.<br>"
                      "2. Click <b>Create API key</b> and copy it.<br>"
                      "3. Paste it below. It's free; no credit card needed.", wrap=True)
        get_key = QPushButton("Get a free key…")
        get_key.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KEY_URL)))
        self.key = QLineEdit(settings.gemini_api_key)
        self.key.setPlaceholderText("Paste your API key")
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        test = QPushButton("Test key")
        test.clicked.connect(self.test_key)
        row = QHBoxLayout()
        row.addWidget(self.key, 1)
        row.addWidget(test)
        self.status = label("", "hint")
        layout = QVBoxLayout(self)
        layout.addWidget(steps)
        layout.addWidget(get_key, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(6)
        layout.addLayout(row)
        layout.addWidget(self.status)
        layout.addStretch(1)
        layout.addWidget(label(PRIVACY_NOTE, "hint", wrap=True))

    def _show(self, text: str, ok: bool | None) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {MUTED if ok is None else (ACCENT if ok else ERROR)};")

    def test_key(self) -> bool:
        key = self.key.text().strip()
        if not key:
            self._show("Paste a key first, or skip this step.", False)
            return False
        self._show("Testing key…", None)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._check_key(key, self._model)
        except gemini.GeminiError as exc:
            self._show(f"That key didn't work: {exc}", False)
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self._show("The key works.", True)
        return True


class HotkeyVoicePage(QWizardPage):
    def __init__(self, settings: Settings):
        super().__init__()
        self.setTitle("Capture hotkey and voice")
        self.setSubTitle("Press the hotkey anywhere in Windows while you watch or read.")
        self._settings = settings
        self._target: str | None = None
        self.hotkey = QKeySequenceEdit(QKeySequence(settings.hotkey))
        self.hotkey.setMaximumSequenceLength(1)
        self.region = QComboBox()
        self.gender = QComboBox()
        self.gender.addItem("Female", "female")
        self.gender.addItem("Male", "male")
        self.error = label("", "errorText")
        form = make_form()
        form.addRow(form_label("Hotkey"), self.hotkey)
        form.addRow(form_label("Accent"), self.region)
        form.addRow(form_label("Voice"), self.gender)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addStretch(1)

    def set_target(self, target_code: str) -> None:
        self._target = target_code
        self.region.clear()
        for code, name in regions(target_code):
            self.region.addItem(name, code)
        region, gender = self._settings.voice_pref(target_code)
        self.region.setCurrentIndex(max(self.region.findData(resolve_region(target_code, region)), 0))
        self.gender.setCurrentIndex(max(self.gender.findData(gender), 0))

    @property
    def target(self) -> str | None:
        return self._target

    def hotkey_text(self) -> str:
        return self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText)

    def validatePage(self) -> bool:  # noqa: N802 (Qt override)
        try:
            parse_hotkey(self.hotkey_text())
        except ValueError as exc:
            self.error.setText(f"Hotkey: {exc}")
            return False
        self.error.setText("")
        return True


class SetupWizard(QWizard):
    def __init__(self, settings: Settings, *,
                 check_key: Callable[[str, str], None] = gemini.check_key, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Set up ImmersionVault")
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(560, 420)
        self._settings = settings
        self.languages = LanguagesPage(settings)
        self.key_page = KeyPage(settings, check_key)
        self.voice = HotkeyVoicePage(settings)
        for page in (self.languages, self.key_page, self.voice):
            self.addPage(page)
        self.setButtonText(QWizard.WizardButton.FinishButton, "Start")
        self.currentIdChanged.connect(self._on_page_changed)

    def _on_page_changed(self, _page_id: int) -> None:
        if self.currentPage() is self.voice:
            self.voice.set_target(self.languages.target.currentData())

    def result_settings(self) -> Settings:
        """Settings from whatever was chosen; invalid choices fall back to the starting values."""
        native = self.languages.native.currentData()
        target = self.languages.target.currentData()
        if not valid_pair(native, target):
            native, target = self._settings.native_language, self._settings.target_language
        hotkey = self.voice.hotkey_text()
        try:
            parse_hotkey(hotkey)
        except ValueError:
            hotkey = self._settings.hotkey
        new = replace(self._settings, native_language=native, target_language=target,
                      gemini_api_key=self.key_page.key.text().strip(), hotkey=hotkey)
        if self.voice.target == target and self.voice.region.count():
            new = new.with_voice_pref(target, self.voice.region.currentData(),
                                      self.voice.gender.currentData())
        return new
