"""Settings page: Gemini key, hotkey, default voice, data folder."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QFrame, QHBoxLayout, QKeySequenceEdit,
    QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from immersionvault import __version__
from immersionvault.config import Settings
from immersionvault.enrichment import gemini
from immersionvault.languages import NATIVES, regions, target_name
from immersionvault.ui.theme import (
    ACCENT, ERROR, MUTED, PAGE_MARGINS, Glyph, form_label, glyph_icon, label, make_form,
    page_header, section_title, with_help,
)

CONTENT_MAX_WIDTH = 720


def _section(title: str) -> tuple[QFrame, QFormLayout]:
    card = QFrame()
    card.setObjectName("card")
    outer = QVBoxLayout(card)
    outer.setContentsMargins(20, 16, 20, 18)
    outer.setSpacing(12)
    outer.addWidget(section_title(title))
    form = make_form()
    outer.addLayout(form)
    return card, form


class SettingsView(QWidget):
    def __init__(self, settings: Settings, on_save: Callable[[Settings], str | None],
                 data_dir: Path | None = None,
                 on_run_setup: Callable[[], None] | None = None):
        super().__init__()
        self._on_save = on_save
        self._settings = settings
        self._language = settings.target_language

        # ---- Gemini ----
        gemini_card, form = _section("Gemini (meanings & examples)")
        self.api_key = QLineEdit(placeholderText="Paste your API key")
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        show = QPushButton("Show")
        show.setCheckable(True)
        show.toggled.connect(lambda on: (
            self.api_key.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password),
            show.setText("Hide" if on else "Show")))
        self.test_button = QPushButton("Test key")
        self.test_button.clicked.connect(self._test_key)
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        key_row.addWidget(self.api_key, 1)
        key_row.addWidget(show)
        key_row.addWidget(self.test_button)
        form.addRow(form_label("API key"), with_help(
            key_row, f'Free key from <a style="color:{ACCENT}" href="https://aistudio.google.com/apikey">'
                     "aistudio.google.com/apikey</a>. It stays on this computer."))
        self.model = QLineEdit()
        form.addRow(form_label("Model"), with_help(
            self.model, "Leave as is unless the model stops working. "
                        "Backup models are tried automatically."))

        # ---- capture ----
        capture_card, form = _section("Capture")
        self.hotkey = QKeySequenceEdit()
        self.hotkey.setMaximumSequenceLength(1)
        form.addRow(form_label("Hotkey"), with_help(
            self.hotkey, "Click the box, then press the new key combination. "
                         "It works anywhere in Windows."))
        self.open_existing_key = QKeySequenceEdit()
        self.open_existing_key.setMaximumSequenceLength(1)
        form.addRow(form_label("Open existing card"), with_help(
            self.open_existing_key, "Works only inside the capture window, when it warns "
                                    "about a word you already have."))

        # ---- voice ----
        voice_card, form = _section("Languages & voice")
        self.native = QComboBox()
        for code, lang in NATIVES.items():
            self.native.addItem(lang.name, code)
        form.addRow(form_label("Your language"), with_help(
            self.native, "Meanings, grammar notes and translations are written in this language. "
                         "Existing cards keep theirs until you re-enrich them."))
        self.voice_title = label("", "hint")
        self.voice_title.setContentsMargins(0, 8, 0, 0)
        form.addRow(form_label("Voice for"), self.voice_title)
        self.region = QComboBox()
        self.gender = QComboBox()
        self.gender.addItem("Female", "female")
        self.gender.addItem("Male", "male")
        form.addRow(form_label("Default accent"), self.region)
        form.addRow(form_label("Default voice"), self.gender)
        if on_run_setup is not None:
            rerun = QPushButton("Run setup again")
            rerun.setToolTip("Languages, Gemini key, hotkey and voice, step by step")
            rerun.clicked.connect(lambda: on_run_setup())
            form.addRow(form_label(""), rerun)

        cards = [gemini_card, capture_card, voice_card]

        # ---- data ----
        if data_dir is not None:
            data_card, form = _section("Your data")
            folder = label(str(data_dir))
            folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            open_folder = QPushButton("Open folder")
            open_folder.setIcon(glyph_icon(Glyph.FOLDER, size=16))
            open_folder.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir))))
            folder_row = QHBoxLayout()
            folder_row.addWidget(folder, 1)
            folder_row.addWidget(open_folder)
            form.addRow(form_label("Folder"), with_help(
                folder_row, "To back up, copy vocab.db and the audio folder from here. "
                            "Portable mode: put an empty portable.txt next to "
                            "ImmersionVault.exe to keep the data in that folder instead."))
            cards.append(data_card)

        # ---- footer ----
        self.status = label("")
        save = QPushButton("Save settings")
        save.setObjectName("primary")
        save.setMinimumWidth(140)
        save.clicked.connect(self._save)
        bottom = QHBoxLayout()
        version = label(f"Version {__version__}", "hint")
        bottom.addWidget(version)
        bottom.addSpacing(12)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(save)

        content = QWidget()
        content.setMaximumWidth(CONTENT_MAX_WIDTH)
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(14)
        column.addWidget(page_header("Settings"))
        for card in cards:
            column.addWidget(card)
        column.addLayout(bottom)
        column.addStretch(1)

        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(*PAGE_MARGINS)
        holder_layout.addWidget(content, 1)
        holder_layout.addStretch(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        self.load(settings)

    def load(self, settings: Settings) -> None:
        self._settings = settings
        self.api_key.setText(settings.gemini_api_key)
        self.model.setText(settings.gemini_model)
        self.hotkey.setKeySequence(QKeySequence(settings.hotkey))
        self.open_existing_key.setKeySequence(QKeySequence(settings.open_existing_key))
        self.native.setCurrentIndex(max(self.native.findData(settings.native_language), 0))
        self.set_language(settings.target_language)

    def set_language(self, language: str) -> None:
        """Show the voice settings of the active target language."""
        self._language = language
        self._settings = replace(self._settings, target_language=language)
        self.voice_title.setText(target_name(language))
        self.region.clear()
        for code, region in regions(language):
            self.region.addItem(region, code)
        region, gender = self._settings.voice_pref(language)
        self.region.setCurrentIndex(max(self.region.findData(region), 0))
        self.gender.setCurrentIndex(max(self.gender.findData(gender), 0))

    def _collect(self) -> Settings:
        return replace(
            self._settings,
            gemini_api_key=self.api_key.text().strip(),
            gemini_model=self.model.text().strip() or Settings().gemini_model,
            hotkey=self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText),
            open_existing_key=self.open_existing_key.keySequence().toString(
                QKeySequence.SequenceFormat.PortableText),
            native_language=self.native.currentData(),
        ).with_voice_pref(self._language, self.region.currentData(),
                          self.gender.currentData())

    def _show_status(self, text: str, ok: bool | None) -> None:
        self.status.setText(text)
        color = MUTED if ok is None else (ACCENT if ok else ERROR)
        self.status.setStyleSheet(f"color: {color};")

    def _save(self) -> None:
        new = self._collect()
        error = self._on_save(new)
        if error:
            self._show_status(error, ok=False)
        else:
            self._settings = new
            self._show_status("Settings saved.", ok=True)

    def _test_key(self) -> None:
        key = self.api_key.text().strip()
        if not key:
            self._show_status("Paste an API key first.", ok=False)
            self.api_key.setFocus()
            return
        self._show_status("Testing key…", ok=None)
        self.test_button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()  # paint "Testing…" before the blocking request
        try:
            gemini.check_key(key, self.model.text().strip() or Settings().gemini_model)
        except gemini.GeminiError as exc:
            self._show_status(f"Key test failed: {exc}", ok=False)
        else:
            self._show_status("The key works.", ok=True)
        finally:
            QApplication.restoreOverrideCursor()
            self.test_button.setEnabled(True)
