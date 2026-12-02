"""Searchable, filterable vocabulary table."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLineEdit, QPushButton,
    QStackedWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from immersionvault.db import repo
from immersionvault.stats import BOX_LABELS as INTERVAL_LABELS
from immersionvault.ui.theme import (
    ACCENT, ERROR, FAINT, MUTED, PAGE_MARGINS, Glyph, glyph_icon, label, page_header,
)

# Same wording as the dashboard chart: Daily / Every 3 days / Weekly / Mastered.
BOX_LABELS = {box: INTERVAL_LABELS[box - 1] for box in (1, 2, 3)}
HEADERS = ["Term", "Meaning", "Review", "Added"]
ROW_HEIGHT = 40


def box_text(row: repo.LibraryRow) -> str:
    if row.box is None:
        return "-"
    if row.mastered:
        return "★ Mastered"
    return BOX_LABELS[row.box]


def meaning_cell(row: repo.LibraryRow) -> tuple[str, str | None]:
    """Text and colour for the Meaning column. Pending/failed entries explain themselves."""
    if row.status == "failed":
        return "Enrichment failed · select it and click Retry", ERROR
    if row.status == "pending" or not row.meaning_native:
        return "Enriching…", MUTED
    return row.meaning_native, None


def added_text(created_at: str) -> str:
    try:
        day = date.fromisoformat(created_at[:10])
    except ValueError:
        return created_at[:10]
    return f"{day.day} {day:%b %Y}"


class LibraryView(QWidget):
    def __init__(self, conn: sqlite3.Connection, on_open_card: Callable[[int], None],
                 on_retry: Callable[[int], None], *, language: str,
                 on_export: Callable[[], None], on_open_settings: Callable[[], None]):
        super().__init__()
        self._conn = conn
        self._language = language
        self._on_open_card = on_open_card
        self._on_retry = on_retry
        self._hotkey = "Ctrl+Shift+Space"

        self.search = QLineEdit(placeholderText="Search term, meaning or sentence")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(glyph_icon(Glyph.SEARCH, MUTED, size=16),
                              QLineEdit.ActionPosition.LeadingPosition)
        self.box_filter = QComboBox()
        for text, data in (("Any interval", None), ("Daily", "1"), ("Every 3 days", "2"),
                           ("Weekly", "3"), ("★ Mastered", "mastered")):
            self.box_filter.addItem(text, data)
        self.tag_filter = QComboBox()
        self.status_filter = QComboBox()
        for text, data in (("Any status", None), ("Enriching", "pending"),
                           ("Ready", "enriched"), ("Failed", "failed")):
            self.status_filter.addItem(text, data)
        self._combos = (self.box_filter, self.tag_filter, self.status_filter)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        filters.addWidget(self.search, 3)
        for combo in self._combos:
            combo.setMinimumWidth(120)
            filters.addWidget(combo, 1)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.table.setMouseTracking(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setHighlightSections(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda row, _col: self._open_row(row))
        self.table.itemSelectionChanged.connect(self._update_buttons)

        self.empty_title = label("", "pageTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title.setStyleSheet("font-size: 14pt;")
        self.empty_detail = label("", "pageSubtitle", wrap=True)
        self.empty_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clear_filters_button = QPushButton("Clear filters")
        self.clear_filters_button.clicked.connect(self.clear_filters)
        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_detail)
        empty_layout.addSpacing(10)
        empty_layout.addWidget(self.clear_filters_button, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(2)
        self._body = QStackedWidget()
        self._body.addWidget(self.table)
        self._body.addWidget(empty)

        self.count_label = label("", "hint")
        self.open_button = QPushButton("Open card")
        self.retry_button = QPushButton("Retry enrichment")
        self.retry_button.setIcon(glyph_icon(Glyph.REFRESH, size=16))
        self.open_button.clicked.connect(lambda: self._open_row(self.table.currentRow()))
        self.retry_button.clicked.connect(self._retry_selected)
        self.export_button = QPushButton("Export…")
        self.export_button.setToolTip("Save these cards as an Anki deck or a CSV file")
        self.export_button.clicked.connect(on_export)
        bottom = QHBoxLayout()
        bottom.addWidget(self.count_label)
        bottom.addWidget(self.export_button)
        bottom.addStretch(1)
        bottom.addWidget(self.retry_button)
        bottom.addWidget(self.open_button)

        self.key_banner = QFrame()
        self.key_banner.setObjectName("banner")
        banner_row = QHBoxLayout(self.key_banner)
        banner_row.setContentsMargins(12, 8, 8, 8)
        banner_row.addWidget(label("No Gemini API key yet. Words are saved and voiced, but meanings "
                                   "and examples wait until you add a free key.", wrap=True), 1)
        self.add_key_button = QPushButton("Add key")
        self.add_key_button.clicked.connect(lambda: on_open_settings())
        dismiss = QToolButton()
        dismiss.setText("✕")
        dismiss.setToolTip("Hide for now")
        dismiss.clicked.connect(self.key_banner.hide)
        banner_row.addWidget(self.add_key_button)
        banner_row.addWidget(dismiss)
        self.key_banner.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE_MARGINS)
        layout.setSpacing(14)
        layout.addWidget(page_header("Library", "Every word you've captured. "
                                                "Double-click a word to open and edit it."))
        layout.addWidget(self.key_banner)
        layout.addLayout(filters)
        layout.addWidget(self._body, 1)
        layout.addLayout(bottom)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(200)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(self.schedule_refresh)
        for combo in self._combos:
            combo.currentIndexChanged.connect(self.refresh)
        self._update_buttons()

    def set_capture_hotkey(self, hotkey: str) -> None:
        self._hotkey = hotkey

    def set_language(self, language: str) -> None:
        self._language = language
        self.refresh()

    def set_key_missing(self, missing: bool) -> None:
        self.key_banner.setVisible(missing)

    def schedule_refresh(self) -> None:
        self._debounce.start()

    def _filters_active(self) -> bool:
        return bool(self.search.text().strip()) or any(c.currentData() is not None for c in self._combos)

    def clear_filters(self) -> None:
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        for combo in self._combos:
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.refresh()

    def show_search(self, text: str) -> None:
        """Show every card matching `text`: other filters reset, list refreshed now."""
        self.search.blockSignals(True)
        self.search.setText(text)
        self.search.blockSignals(False)
        for combo in self._combos:
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        self._reload_dynamic_filters()
        rows = repo.search_entries(
            self._conn, text=self.search.text(),
            language=self._language, box=self.box_filter.currentData(),
            tag=self.tag_filter.currentData(), status=self.status_filter.currentData(),
        )
        self.table.setRowCount(len(rows))
        term_font = QFont(self.table.font())
        term_font.setWeight(QFont.Weight.DemiBold)
        italic = QFont(self.table.font())
        italic.setItalic(True)
        for i, row in enumerate(rows):
            meaning, meaning_color = meaning_cell(row)
            cells = [
                (row.term, None, term_font),
                (meaning, meaning_color, italic if meaning_color else None),
                (box_text(row), ACCENT if row.mastered else (FAINT if row.box is None else None), None),
                (added_text(row.created_at), MUTED, None),
            ]
            for col, (text, color, font) in enumerate(cells):
                item = QTableWidgetItem(text)
                if color:
                    item.setForeground(QColor(color))
                if font:
                    item.setFont(font)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row.id)
                    item.setData(Qt.ItemDataRole.UserRole + 1, row.status)
                if col == 1 and row.status == "failed":
                    item.setToolTip("Gemini couldn't enrich this word. Open the card for details.")
                self.table.setItem(i, col, item)
        total = len(rows)
        self.count_label.setText(f"{total} word{'s' if total != 1 else ''}")
        self._update_empty_state(total)
        self._update_buttons()

    def _update_empty_state(self, total: int) -> None:
        if total:
            self._body.setCurrentIndex(0)
            return
        filtered = self._filters_active()
        if filtered:
            self.empty_title.setText("No words match")
            self.empty_detail.setText("Try a different search, or clear the filters.")
        else:
            self.empty_title.setText("Your vault is empty")
            self.empty_detail.setText(f"While you watch or read, press {self._hotkey} "
                                      "to capture a word you don't know.")
        self.clear_filters_button.setVisible(filtered)
        self._body.setCurrentIndex(1)

    def _reload_dynamic_filters(self) -> None:
        options = (
            (self.tag_filter, "All tags", [(name, name) for name in repo.all_tags(self._conn)]),
        )
        for combo, all_label, values in options:
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(all_label, None)
            for text, data in values:
                combo.addItem(text, data)
            index = combo.findData(current) if current is not None else 0
            combo.setCurrentIndex(max(index, 0))
            combo.blockSignals(False)

    def _selected(self) -> tuple[int, str] | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectionModel().hasSelection():
            return None
        return item.data(Qt.ItemDataRole.UserRole), item.data(Qt.ItemDataRole.UserRole + 1)

    def _update_buttons(self) -> None:
        selected = self._selected()
        self.open_button.setEnabled(selected is not None)
        self.retry_button.setVisible(selected is not None and selected[1] == "failed")

    def _open_row(self, row: int) -> None:
        item = self.table.item(row, 0) if row >= 0 else None
        if item is not None:
            self._on_open_card(item.data(Qt.ItemDataRole.UserRole))

    def _retry_selected(self) -> None:
        selected = self._selected()
        if selected is not None:
            self._on_retry(selected[0])
