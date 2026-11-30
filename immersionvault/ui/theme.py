"""Dark theme and a generated app icon (no image assets needed)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

ACCENT = "#4fb3a9"
ERROR = "#e5534b"

STYLESHEET = f"""
QWidget {{ font-size: 10pt; }}
QListWidget#nav {{ background: #1b1d21; border: none; padding-top: 12px; }}
QListWidget#nav::item {{ padding: 10px 16px; }}
QListWidget#nav::item:selected {{ background: #2a2e35; color: {ACCENT}; border-left: 3px solid {ACCENT}; }}
QLineEdit, QPlainTextEdit, QComboBox, QKeySequenceEdit {{
    background: #24272d; border: 1px solid #3a3f47; border-radius: 6px; padding: 5px;
}}
QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QPushButton {{ background: #2f343c; border: 1px solid #3a3f47; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #6b727c; }}
QPushButton#primary {{ background: {ACCENT}; color: #0f1115; border: none; font-weight: 600; }}
QWidget#captureWindow {{ background: #1f2227; border: 2px solid {ACCENT}; border-radius: 10px; }}
QLabel#captureTitle {{ font-size: 13pt; font-weight: 600; color: {ACCENT}; }}
QLabel#hint {{ color: #8b929c; font-size: 9pt; }}
QTableWidget {{ gridline-color: #2a2e35; }}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor("#16181c"))
    p.setColor(QPalette.ColorRole.WindowText, QColor("#e6e8eb"))
    p.setColor(QPalette.ColorRole.Base, QColor("#1f2227"))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor("#24272d"))
    p.setColor(QPalette.ColorRole.Text, QColor("#e6e8eb"))
    p.setColor(QPalette.ColorRole.Button, QColor("#2f343c"))
    p.setColor(QPalette.ColorRole.ButtonText, QColor("#e6e8eb"))
    p.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#0f1115"))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor("#24272d"))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor("#e6e8eb"))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor("#6b727c"))
    app.setPalette(p)
    app.setStyleSheet(STYLESHEET)


def make_app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(ACCENT))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setPen(QColor("#0f1115"))
    painter.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "IV")
    painter.end()
    return QIcon(pixmap)
