"""Main window: sidebar navigation + stacked pages. Closing hides to tray."""
from __future__ import annotations

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget

PAGES = ("library", "settings")


class MainWindow(QMainWindow):
    def __init__(self, library: QWidget, settings_view: QWidget):
        super().__init__()
        self.setWindowTitle("ImmersionVault")
        self.resize(1040, 680)
        self._nav = QListWidget()
        self._nav.setObjectName("nav")
        self._nav.setFixedWidth(170)
        self._stack = QStackedWidget()
        for label, widget in (("Library", library), ("Settings", settings_view)):
            self._nav.addItem(label)
            self._stack.addWidget(widget)
        self._nav.currentRowChanged.connect(self._stack.setCurrentIndex)
        self._nav.setCurrentRow(0)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._nav)
        layout.addWidget(self._stack, 1)
        self.setCentralWidget(central)

    def show_page(self, name: str) -> None:
        self._nav.setCurrentRow(PAGES.index(name))

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
