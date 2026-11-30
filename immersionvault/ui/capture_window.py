"""Compact always-on-top capture window opened by the global hotkey."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QVBoxLayout, QWidget

from immersionvault.languages import region_label, regions
from immersionvault.text_utils import clipboard_prefill, parse_tags
from immersionvault.ui.theme import ERROR


@dataclass(frozen=True)
class CaptureData:
    term: str
    sentence: str | None
    source: str | None
    tags: list[str]
    voice_region: str | None


class CaptureWindow(QWidget):
    def __init__(self, on_save: Callable[[CaptureData], None]):
        super().__init__(
            None,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._on_save = on_save
        self.setObjectName("captureWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(480)

        title = QLabel("Capture")
        title.setObjectName("captureTitle")
        self.term = QLineEdit(placeholderText="Word or expression (required)")
        self.sentence = QLineEdit(placeholderText="Sentence where you found it (optional)")
        self.source = QLineEdit(placeholderText="Source, e.g. show + timestamp (optional)")
        self.tags = QLineEdit(placeholderText="Tags, comma-separated (optional)")
        self.accent = QComboBox()
        hint = QLabel("Enter to save  ·  Esc to cancel")
        hint.setObjectName("hint")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        for widget in (title, self.term, self.sentence, self.source, self.tags, self.accent, hint):
            layout.addWidget(widget)

        for edit in (self.term, self.sentence, self.source, self.tags):
            edit.returnPressed.connect(self._save)
        QShortcut(QKeySequence("Esc"), self, activated=self.hide)

    def open(self, clipboard_text: str, last_source: str, language: str, default_region: str) -> None:
        self.term.clear()
        self.term.setStyleSheet("")
        self.sentence.setText(clipboard_prefill(clipboard_text))
        self.source.setText(last_source)
        self.tags.clear()
        self.accent.clear()
        self.accent.addItem(f"Default accent ({region_label(language, default_region)})", None)
        for code, label in regions(language):
            self.accent.addItem(label, code)

        self.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()
        self.move(geometry.center() - self.rect().center())
        self.show()
        self.raise_()
        self.activateWindow()
        self.term.setFocus()

    def _save(self) -> None:
        term = self.term.text().strip()
        if not term:
            self.term.setStyleSheet(f"border: 1px solid {ERROR};")
            self.term.setFocus()
            return
        self._on_save(CaptureData(
            term=term,
            sentence=self.sentence.text().strip() or None,
            source=self.source.text().strip() or None,
            tags=parse_tags(self.tags.text()),
            voice_region=self.accent.currentData(),
        ))
        self.hide()
