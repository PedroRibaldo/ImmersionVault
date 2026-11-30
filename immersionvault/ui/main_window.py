"""Main window: sidebar navigation + stacked pages. Closing hides to tray."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QMainWindow, QStackedWidget, QVBoxLayout, QWidget,
)

from immersionvault.ui.theme import ACCENT, TEXT, Glyph, glyph_icon, label, make_app_icon

NAV_GLYPHS = {
    "quiz": Glyph.QUIZ,
    "library": Glyph.LIBRARY,
    "dashboard": Glyph.DASHBOARD,
    "settings": Glyph.SETTINGS,
}


class MainWindow(QMainWindow):
    page_changed = Signal(str)

    def __init__(self, pages: list[tuple[str, str, QWidget]]):
        """pages: (key, sidebar label, widget) in sidebar order."""
        super().__init__()
        self.setWindowTitle("ImmersionVault")
        self.setWindowIcon(make_app_icon())
        self.resize(1080, 700)
        self.setMinimumSize(860, 560)
        self._keys = [key for key, _, _ in pages]
        self._nav = QListWidget()
        self._nav.setObjectName("nav")
        self._nav.setIconSize(QSize(18, 18))
        self._nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stack = QStackedWidget()
        for key, text, widget in pages:
            self._nav.addItem(text)
            glyph = NAV_GLYPHS.get(key)
            if glyph:
                self._nav.item(self._nav.count() - 1).setIcon(
                    glyph_icon(glyph, active_color=ACCENT, size=18))
            self._stack.addWidget(widget)
        self._nav.currentRowChanged.connect(self._on_row_changed)
        self._nav.setCurrentRow(0)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._stack, 1)
        self.setCentralWidget(central)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)

        logo = QLabel()
        logo.setPixmap(make_app_icon().pixmap(26, 26))
        brand = QHBoxLayout()
        brand.setContentsMargins(20, 20, 16, 18)
        brand.setSpacing(10)
        brand.addWidget(logo)
        brand.addWidget(label("ImmersionVault", "brand"), 1)

        hint = QFrame()
        hint.setObjectName("captureHint")
        hint_layout = QVBoxLayout(hint)
        hint_layout.setContentsMargins(12, 10, 12, 12)
        hint_layout.setSpacing(6)
        hint_layout.addWidget(label("Capture a word", "hint"))
        self._hotkey_label = label("", "kbd")
        self._hotkey_label.setStyleSheet(f"color: {TEXT};")
        hint_layout.addWidget(self._hotkey_label, 0, Qt.AlignmentFlag.AlignLeft)
        hint.setToolTip("Press this anywhere in Windows while watching or reading")

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 14)
        layout.setSpacing(0)
        layout.addLayout(brand)
        layout.addWidget(self._nav, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(12, 0, 12, 0)
        footer.addWidget(hint)
        layout.addLayout(footer)
        return sidebar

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

    def set_capture_hotkey(self, hotkey: str) -> None:
        self._hotkey_label.setText(hotkey)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()
