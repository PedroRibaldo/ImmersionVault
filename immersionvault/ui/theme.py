"""Design tokens, dark theme, icon glyphs and small layout helpers (no image assets needed).

Every colour used by the UI lives here. Views import tokens instead of writing hex values.
Icons come from the Windows icon font (Segoe Fluent Icons, or MDL2 Assets on Windows 10),
so they share one monochrome style and follow the theme colours.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel, QLayout, QVBoxLayout, QWidget

# ---------- colour tokens ----------
BG = "#16181c"           # window background
SIDEBAR = "#1b1d21"
SURFACE = "#1f2227"      # cards, tables, tiles
SURFACE_2 = "#24272d"    # inputs
RAISED = "#2a2e35"       # hover / selected rows
BORDER = "#30353d"
BORDER_STRONG = "#3a3f47"
TEXT = "#e6e8eb"
MUTED = "#8b929c"        # secondary text (6:1 on BG)
FAINT = "#6b727c"        # placeholders, disabled
ACCENT = "#4fb3a9"
ACCENT_HOVER = "#63c2b8"
ACCENT_PRESSED = "#43a096"
ON_ACCENT = "#0f1115"
ERROR = "#e5534b"
WARNING = "#d29922"

UI_FONTS = ["Segoe UI Variable Text", "Segoe UI"]
ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]

# Width of the label column in forms, so fields line up across sections.
FORM_LABEL_WIDTH = 110

# Standard page padding (left, top, right, bottom) and vertical rhythm.
PAGE_MARGINS = (28, 22, 28, 20)
SECTION_GAP = 18


class Glyph:
    """Code points shared by Segoe Fluent Icons and Segoe MDL2 Assets."""
    QUIZ = ""
    LIBRARY = ""
    DASHBOARD = ""
    SETTINGS = ""
    PLAY = ""
    VOLUME = ""
    DELETE = ""
    REFRESH = ""
    RESET = ""
    ADD = ""
    SEARCH = ""
    FOLDER = ""
    KEYBOARD = ""
    CHECK = ""
    WARNING = ""
    CHEVRON_DOWN = ""


def glyph_html(glyph: str, color: str = MUTED, size_pt: int = 12) -> str:
    """An icon-font glyph for use inside rich-text labels."""
    families = ",".join(f"'{f}'" for f in ICON_FONTS)
    return f'<span style="font-family:{families}; font-size:{size_pt}pt; color:{color}">{glyph}</span>'


STYLESHEET = f"""
QWidget {{ font-size: 10pt; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER_STRONG}; padding: 4px 6px; }}

/* ---------- sidebar ---------- */
QFrame#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QLabel#brand {{ font-size: 12pt; font-weight: 600; }}
QListWidget#nav {{ background: transparent; border: none; outline: none; }}
QListWidget#nav::item {{ padding: 9px 12px; margin: 2px 10px; border-radius: 8px; color: {MUTED}; }}
QListWidget#nav::item:hover {{ background: {SURFACE}; color: {TEXT}; }}
QListWidget#nav::item:selected {{ background: {RAISED}; color: {TEXT}; }}
QFrame#captureHint {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}

/* ---------- typography roles ---------- */
QLabel#pageTitle {{ font-size: 17pt; font-weight: 600; }}
QLabel#pageSubtitle {{ color: {MUTED}; }}
QLabel#sectionTitle {{ color: {MUTED}; font-size: 8.5pt; font-weight: 600; letter-spacing: 1px; }}
QLabel#hint {{ color: {MUTED}; font-size: 9pt; }}
QLabel#fieldLabel {{ color: {MUTED}; font-size: 9pt; }}
QLabel#errorText {{ color: {ERROR}; font-size: 9pt; }}
QLabel#kbd {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 4px;
    padding: 1px 6px; font-size: 8.5pt; color: {TEXT};
}}
QLabel#pill {{
    background: {RAISED}; color: {ACCENT}; border-radius: 10px; padding: 3px 10px;
    font-size: 8.5pt; font-weight: 600; letter-spacing: 1px;
}}

/* ---------- surfaces ---------- */
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#banner {{ background: {SURFACE}; border: 1px solid {BORDER}; border-left: 3px solid {WARNING}; border-radius: 8px; }}
QFrame#bannerError {{ background: {SURFACE}; border: 1px solid {BORDER}; border-left: 3px solid {ERROR}; border-radius: 8px; }}
QFrame#dialogFooter {{ background: {SIDEBAR}; border-top: 1px solid {BORDER}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ---------- inputs ---------- */
QLineEdit, QPlainTextEdit, QComboBox, QKeySequenceEdit {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 6px;
    padding: 6px 8px; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT};
}}
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover {{ border-color: #4a505a; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QKeySequenceEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit[invalid="true"] {{ border-color: {ERROR}; }}
QLineEdit#termInput {{ font-size: 13pt; padding: 8px 10px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; outline: none;
    selection-background-color: {RAISED}; selection-color: {TEXT}; padding: 4px;
}}

/* ---------- buttons ---------- */
QPushButton, QToolButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 6px;
    padding: 7px 14px; min-height: 18px;
}}
QToolButton {{ padding: 5px 8px; }}
QPushButton:hover, QToolButton:hover {{ background: {RAISED}; border-color: #4a505a; }}
QPushButton:pressed, QToolButton:pressed {{ background: {BORDER}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {FAINT}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton:checked {{ background: {RAISED}; border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; border: 1px solid {ACCENT}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#primary:pressed {{ background: {ACCENT_PRESSED}; }}
QPushButton#primary:focus {{ border-color: {TEXT}; }}
QPushButton#primary:disabled {{ background: {RAISED}; color: {FAINT}; border-color: {RAISED}; }}
QPushButton#danger {{ background: transparent; color: {ERROR}; border: 1px solid transparent; }}
QPushButton#danger:hover {{ background: #2d1f20; border-color: {ERROR}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {MUTED}; }}
QPushButton#ghost:hover {{ background: {SURFACE}; color: {TEXT}; }}

/* ---------- tables ---------- */
QTableWidget {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px;
    gridline-color: transparent; outline: none;
    selection-background-color: {RAISED}; selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 0 10px; border-bottom: 1px solid {BORDER}; }}
QTableWidget::item:hover {{ background: #25292f; }}
QTableWidget::item:selected {{ background: {RAISED}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER_STRONG};
    padding: 8px 10px; font-size: 9pt; font-weight: 600;
}}
QTableCornerButton::section {{ background: {SURFACE}; border: none; }}

/* ---------- scrollbars & progress ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_STRONG}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #4a505a; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER_STRONG}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}

/* ---------- capture window ---------- */
QWidget#captureWindow {{ background: {SURFACE}; border: 1px solid {ACCENT}; border-radius: 12px; }}
QLabel#captureTitle {{ font-size: 12pt; font-weight: 600; }}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(UI_FONTS)
    font.setPointSizeF(10)
    app.setFont(font)
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor(BG))
    p.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Base, QColor(SURFACE))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor(SURFACE_2))
    p.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Button, QColor(SURFACE_2))
    p.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(ON_ACCENT))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor(RAISED))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor(FAINT))
    p.setColor(QPalette.ColorRole.Link, QColor(ACCENT))
    app.setPalette(p)
    app.setStyleSheet(STYLESHEET + _combo_arrow_rule())


def _combo_arrow_rule() -> str:
    """QSS can only draw a custom combo arrow from an image file, so render one once."""
    path = Path(tempfile.gettempdir()) / "immersionvault-chevron.png"
    try:
        _glyph_pixmap(Glyph.CHEVRON_DOWN, MUTED, 12).save(str(path))
    except OSError:
        return ""
    return f"\nQComboBox::down-arrow {{ image: url({path.as_posix()}); width: 12px; height: 12px; }}\n"


# ---------- icons ----------

def _glyph_pixmap(glyph: str, color: str, size: int) -> QPixmap:
    ratio = 2  # render at 2x so icons stay crisp on high-DPI screens
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont()
    font.setFamilies(ICON_FONTS)
    font.setPixelSize(round(size * 0.8))
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return pixmap


def glyph_icon(glyph: str, color: str = MUTED, active_color: str | None = None,
               size: int = 20) -> QIcon:
    """Monochrome icon from the Windows icon font. `active_color` is used when selected."""
    icon = QIcon(_glyph_pixmap(glyph, color, size))
    if active_color:
        icon.addPixmap(_glyph_pixmap(glyph, active_color, size), QIcon.Mode.Selected)
    icon.addPixmap(_glyph_pixmap(glyph, FAINT, size), QIcon.Mode.Disabled)
    return icon


def make_app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(ACCENT))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setPen(QColor(ON_ACCENT))
    painter.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "IV")
    painter.end()
    return QIcon(pixmap)


# ---------- layout helpers ----------

def label(text: str = "", role: str | None = None, *, wrap: bool = False) -> QLabel:
    """A QLabel with a typography role from the stylesheet (pageTitle, hint, sectionTitle…)."""
    widget = QLabel(text)
    if role:
        widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def form_label(text: str) -> QLabel:
    """Left-column form label: fixed width so fields align across sections, top-aligned
    with the first line of its field (which may have help text underneath)."""
    widget = label(text, "fieldLabel")
    widget.setFixedWidth(FORM_LABEL_WIDTH)
    widget.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    widget.setContentsMargins(0, 8, 0, 0)
    return widget


def with_help(field: QWidget | QLayout, help_text: str) -> QWidget:
    """A field with a short explanation directly underneath it."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 6)
    layout.setSpacing(5)
    if isinstance(field, QLayout):
        layout.addLayout(field)
    else:
        layout.addWidget(field)
    hint = label(help_text, "hint", wrap=True)
    hint.setOpenExternalLinks(True)
    layout.addWidget(hint)
    return box


def make_form() -> QFormLayout:
    form = QFormLayout()
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    form.setHorizontalSpacing(16)
    form.setVerticalSpacing(8)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def section_title(text: str) -> QLabel:
    return label(text.upper(), "sectionTitle")


def page_header(title: str, subtitle: str | None = None) -> QWidget:
    header = QWidget()
    layout = QVBoxLayout(header)
    layout.setContentsMargins(0, 0, 0, 4)
    layout.setSpacing(2)
    layout.addWidget(label(title, "pageTitle"))
    if subtitle:
        layout.addWidget(label(subtitle, "pageSubtitle", wrap=True))
    return header


def set_invalid(widget: QWidget, invalid: bool) -> None:
    """Toggle the red error border on an input (re-polishes so the stylesheet re-applies)."""
    widget.setProperty("invalid", invalid)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
