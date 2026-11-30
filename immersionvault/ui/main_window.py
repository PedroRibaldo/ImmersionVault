"""Main window: sidebar navigation + stacked pages. Closing hides to tray."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget


class MainWindow(QMainWindow):
    page_changed = Signal(str)

    def __init__(self, pages: list[tuple[str, str, QWidget]]):
        """pages: (key, sidebar label, widget) in sidebar order."""
        super().__init__()
        self.setWindowTitle("ImmersionVault")
        self.resize(1040, 680)
        self._keys = [key for key, _, _ in pages]
        self._nav = QListWidget()
        self._nav.setObjectName("nav")
        self._nav.setFixedWidth(170)
        self._stack = QStackedWidget()
        for _, label, widget in pages:
            self._nav.addItem(label)
            self._stack.addWidget(widget)
        self._nav.currentRowChanged.connect(self._on_row_changed)
        self._nav.setCurrentRow(0)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._nav)
        layout.addWidget(self._stack, 1)
        self.setCentralWidget(central)

    def _on_row_changed(self, row: int) -> None:
        self._stack.setCurrentIndex(row)
        if 0 <= row < len(self._keys):
            self.page_changed.emit(self._keys[row])

    def show_page(self, key: str) -> None:
        self._nav.setCurrentRow(self._keys.index(key))

    def current_page(self) -> str:
        return self._keys[self._nav.currentRow()]

    def set_nav_label(self, key: str, text: str) -> None:
        self._nav.item(self._keys.index(key)).setText(text)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
