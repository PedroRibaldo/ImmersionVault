"""Compact always-on-top capture window opened by the global hotkey."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from immersionvault.languages import region_label, regions, target_name
from immersionvault.text_utils import clipboard_prefill, parse_tags
from immersionvault.ui.quiz_view import key_legend_html
from immersionvault.ui.theme import label, set_invalid


@dataclass(frozen=True)
class CaptureData:
    term: str
    sentence: str | None
    source: str | None
    tags: list[str]
    voice_region: str | None


def _field(caption: str, widget: QWidget) -> QWidget:
    """A small caption above its input, so prefilled fields stay identifiable."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    caption_label = label(caption, "fieldLabel")
    caption_label.setBuddy(widget)
    layout.addWidget(caption_label)
    layout.addWidget(widget)
    return box


class _DragHandle(QWidget):
    """The title strip of the frameless capture window. A left-button press hands the
    drag to Windows (startSystemMove), so it snaps and handles DPI like a real title bar."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        handle = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle is not None:
            handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)


class CaptureWindow(QWidget):
    def __init__(self, on_save: Callable[[CaptureData], None]):
        super().__init__(
            None,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._on_save = on_save
        self.setObjectName("captureWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(520)

        self.term = QLineEdit(placeholderText="The word or expression you just heard")
        self.term.setObjectName("termInput")
        self.term.textEdited.connect(self._clear_error)
        self.error = label("Type the word or expression first.", "errorText")
        self.error.setVisible(False)
        self.sentence = QLineEdit(placeholderText="The sentence where you found it")
        self.source = QLineEdit(placeholderText="e.g. show + timestamp")
        self.tags = QLineEdit(placeholderText="e.g. slang, food")
        self.accent = QComboBox()

        self.drag_handle = _DragHandle()
        title_row = QHBoxLayout(self.drag_handle)
        title_row.setContentsMargins(20, 16, 20, 0)
        self.title = label("Capture a word", "captureTitle")
        title_row.addWidget(self.title)
        title_row.addStretch(1)
        hint = label("", "hint")
        hint.setText(key_legend_html([("Enter", "save"), ("Esc", "cancel")]))
        title_row.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(_field("Sentence  (optional)", self.sentence), 0, 0, 1, 2)
        grid.addWidget(_field("Source  (optional)", self.source), 1, 0)
        grid.addWidget(_field("Tags  (optional)", self.tags), 1, 1)
        grid.addWidget(_field("Voice accent", self.accent), 2, 0, 1, 2)

        body = QVBoxLayout()
        body.setContentsMargins(20, 0, 20, 0)
        body.setSpacing(10)
        body.addWidget(_field("Word or expression", self.term))
        body.addWidget(self.error)
        body.addLayout(grid)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 18)
        layout.setSpacing(10)
        layout.addWidget(self.drag_handle)
        layout.addLayout(body)

        for edit in (self.term, self.sentence, self.source, self.tags):
            edit.returnPressed.connect(self._save)
        QShortcut(QKeySequence("Esc"), self, activated=self.hide)

    def open(self, clipboard_text: str, language: str, default_region: str) -> None:
        self.title.setText(f"Capture a word · {target_name(language)}")
        self.term.clear()
        self._clear_error()
        self.sentence.setText(clipboard_prefill(clipboard_text))
        self.source.clear()
        self.tags.clear()
        self.accent.clear()
        self.accent.addItem(f"Default ({region_label(language, default_region)})", None)
        for code, region in regions(language):
            self.accent.addItem(region, code)

        self.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()
        self.move(geometry.center() - self.rect().center())
        self.show()
        self.raise_()
        self.activateWindow()
        self.term.setFocus()

    def _clear_error(self, *_args) -> None:
        set_invalid(self.term, False)
        if self.error.isVisible():
            self.error.setVisible(False)
            self.adjustSize()

    def _save(self) -> None:
        term = self.term.text().strip()
        if not term:
            set_invalid(self.term, True)
            self.error.setVisible(True)
            self.adjustSize()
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
