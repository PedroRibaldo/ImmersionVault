"""Searchable, filterable vocabulary table."""
from __future__ import annotations

import sqlite3
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from immersionvault.db import repo
from immersionvault.languages import LANGUAGE_NAMES

BOX_LABELS = {1: "1 · daily", 2: "2 · 3-day", 3: "3 · weekly"}
HEADERS = ["Term", "Meaning", "Box", "Status", "Added"]


def box_text(row: repo.LibraryRow) -> str:
    if row.box is None:
        return "—"
    if row.mastered:
        return "★ mastered"
    return BOX_LABELS[row.box]


class LibraryView(QWidget):
    def __init__(self, conn: sqlite3.Connection, on_open_card: Callable[[int], None],
                 on_retry: Callable[[int], None]):
        super().__init__()
        self._conn = conn
        self._on_open_card = on_open_card
        self._on_retry = on_retry

        self.search = QLineEdit(placeholderText="Search term, meaning or sentence…")
        self.search.setClearButtonEnabled(True)
        self.language_filter = QComboBox()
        self.box_filter = QComboBox()
        for label, data in (("All boxes", None), ("Box 1 · daily", "1"), ("Box 2 · 3-day", "2"),
                            ("Box 3 · weekly", "3"), ("★ Mastered", "mastered")):
            self.box_filter.addItem(label, data)
        self.tag_filter = QComboBox()
        self.status_filter = QComboBox()
        for label, data in (("Any status", None), ("Pending", "pending"),
                            ("Enriched", "enriched"), ("Failed", "failed")):
            self.status_filter.addItem(label, data)

        filters = QHBoxLayout()
        filters.addWidget(self.search, 3)
        for combo in (self.language_filter, self.box_filter, self.tag_filter, self.status_filter):
            filters.addWidget(combo, 1)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda row, _col: self._open_row(row))
        self.table.itemSelectionChanged.connect(self._update_buttons)

        self.count_label = QLabel()
        self.open_button = QPushButton("Open card")
        self.retry_button = QPushButton("Retry enrichment")
        self.open_button.clicked.connect(lambda: self._open_row(self.table.currentRow()))
        self.retry_button.clicked.connect(self._retry_selected)
        bottom = QHBoxLayout()
        bottom.addWidget(self.count_label)
        bottom.addStretch(1)
        bottom.addWidget(self.retry_button)
        bottom.addWidget(self.open_button)

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(bottom)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(200)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(self.schedule_refresh)
        for combo in (self.language_filter, self.box_filter, self.tag_filter, self.status_filter):
            combo.currentIndexChanged.connect(self.refresh)
        self._update_buttons()

    def schedule_refresh(self) -> None:
        self._debounce.start()

    def refresh(self) -> None:
        self._reload_dynamic_filters()
        rows = repo.search_entries(
            self._conn, text=self.search.text(),
            language=self.language_filter.currentData(), box=self.box_filter.currentData(),
            tag=self.tag_filter.currentData(), status=self.status_filter.currentData(),
        )
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row.term, row.meaning_pt or "…", box_text(row), row.status, row.created_at[:10]]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row.id)
                    item.setData(Qt.ItemDataRole.UserRole + 1, row.status)
                self.table.setItem(i, col, item)
        self.count_label.setText(f"{len(rows)} entries")
        self._update_buttons()

    def _reload_dynamic_filters(self) -> None:
        options = (
            (self.language_filter, "All languages",
             [(LANGUAGE_NAMES.get(code, code), code) for code in repo.languages_in_use(self._conn)]),
            (self.tag_filter, "All tags", [(name, name) for name in repo.all_tags(self._conn)]),
        )
        for combo, all_label, values in options:
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(all_label, None)
            for label, data in values:
                combo.addItem(label, data)
            index = combo.findData(current) if current is not None else 0
            combo.setCurrentIndex(max(index, 0))
            combo.blockSignals(False)

    def _selected(self) -> tuple[int, str] | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole), item.data(Qt.ItemDataRole.UserRole + 1)

    def _update_buttons(self) -> None:
        selected = self._selected()
        self.open_button.setEnabled(selected is not None)
        self.retry_button.setEnabled(selected is not None and selected[1] == "failed")

    def _open_row(self, row: int) -> None:
        item = self.table.item(row, 0) if row >= 0 else None
        if item is not None:
            self._on_open_card(item.data(Qt.ItemDataRole.UserRole))

    def _retry_selected(self) -> None:
        selected = self._selected()
        if selected is not None:
            self._on_retry(selected[0])
