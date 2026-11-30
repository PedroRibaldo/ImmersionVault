"""Settings page: Gemini key, hotkey, default voice."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QHBoxLayout, QKeySequenceEdit, QLabel,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from immersionvault.config import Settings
from immersionvault.enrichment import gemini
from immersionvault.languages import regions
from immersionvault.ui.theme import ACCENT, ERROR


class SettingsView(QWidget):
    def __init__(self, settings: Settings, on_save: Callable[[Settings], str | None],
                 data_dir: Path | None = None):
        super().__init__()
        self._on_save = on_save
        self._settings = settings

        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        show = QPushButton("Show")
        show.setCheckable(True)
        show.toggled.connect(lambda on: self.api_key.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        test = QPushButton("Test")
        test.clicked.connect(self._test_key)
        key_row = QHBoxLayout()
        key_row.addWidget(self.api_key, 1)
        key_row.addWidget(show)
        key_row.addWidget(test)

        help_label = QLabel('Get a free key at <a href="https://aistudio.google.com/apikey">'
                            "aistudio.google.com/apikey</a>")
        help_label.setOpenExternalLinks(True)
        self.model = QLineEdit()
        self.hotkey = QKeySequenceEdit()
        self.hotkey.setMaximumSequenceLength(1)
        self.region = QComboBox()
        for code, label in regions(settings.target_language):
            self.region.addItem(label, code)
        self.gender = QComboBox()
        self.gender.addItem("Female", "female")
        self.gender.addItem("Male", "male")

        form = QFormLayout()
        form.addRow("Gemini API key", key_row)
        form.addRow("", help_label)
        form.addRow("Gemini model", self.model)
        form.addRow("Capture hotkey", self.hotkey)
        form.addRow("Default accent", self.region)
        form.addRow("Default voice", self.gender)
        form.addRow("Native language", QLabel("Brazilian Portuguese (pt-BR)"))
        if data_dir is not None:
            folder = QLabel(str(data_dir))
            folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            open_folder = QPushButton("Open folder")
            open_folder.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir))))
            folder_row = QHBoxLayout()
            folder_row.addWidget(folder, 1)
            folder_row.addWidget(open_folder)
            form.addRow("Data folder", folder_row)
            form.addRow("", QLabel("Back up vocab.db and the audio folder from here."))

        self.status = QLabel()
        save = QPushButton("Save settings")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addStretch(1)
        layout.addLayout(bottom)
        self.load(settings)

    def load(self, settings: Settings) -> None:
        self._settings = settings
        self.api_key.setText(settings.gemini_api_key)
        self.model.setText(settings.gemini_model)
        self.hotkey.setKeySequence(QKeySequence(settings.hotkey))
        self.region.setCurrentIndex(max(self.region.findData(settings.default_voice_region), 0))
        self.gender.setCurrentIndex(max(self.gender.findData(settings.default_voice_gender), 0))

    def _collect(self) -> Settings:
        return replace(
            self._settings,
            gemini_api_key=self.api_key.text().strip(),
            gemini_model=self.model.text().strip() or Settings().gemini_model,
            hotkey=self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText),
            default_voice_region=self.region.currentData(),
            default_voice_gender=self.gender.currentData(),
        )

    def _show_status(self, text: str, ok: bool) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {ACCENT if ok else ERROR};")

    def _save(self) -> None:
        new = self._collect()
        error = self._on_save(new)
        if error:
            self._show_status(error, ok=False)
        else:
            self._settings = new
            self._show_status("Saved.", ok=True)

    def _test_key(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            gemini.check_key(self.api_key.text().strip(), self.model.text().strip() or Settings().gemini_model)
        except gemini.GeminiError as exc:
            self._show_status(f"Key test failed: {exc}", ok=False)
        else:
            self._show_status("Key works ✓", ok=True)
        finally:
            QApplication.restoreOverrideCursor()
