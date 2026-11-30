"""Progress dashboard: stat tiles + growth and box-distribution charts (Matplotlib)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import matplotlib

matplotlib.use("QtAgg")
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget  # noqa: E402

from immersionvault import dashboard_service  # noqa: E402
from immersionvault.languages import target_name  # noqa: E402
from immersionvault.ui.theme import (  # noqa: E402
    BORDER, MUTED as TEXT_MUTED, PAGE_MARGINS, RAISED, SURFACE, TEXT, page_header,
)

# Dark-mode categorical slots 1-3 of the reference palette, validated against SURFACE.
SERIES = {"captured": "#338ced", "reached": "#e76624", "mastered": "#00a888"}
BAR_COLOR = "#338ced"
GRID = "#2e333a"

TILE_STYLE = f"""
QFrame#tile {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel#tileValue {{ font-size: 22pt; font-weight: 600; color: {TEXT}; }}
QLabel#tileCaption {{ color: {TEXT_MUTED}; font-size: 9pt; letter-spacing: 1px; }}
QLabel#tileSub {{ color: {TEXT_MUTED}; font-size: 9pt; }}
"""


class StatTile(QFrame):
    def __init__(self, caption: str):
        super().__init__()
        self.setObjectName("tile")
        self.value = QLabel("—")
        self.value.setObjectName("tileValue")
        cap = QLabel(caption.upper())
        cap.setObjectName("tileCaption")
        self.sub = QLabel("")
        self.sub.setObjectName("tileSub")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)
        layout.addWidget(cap)
        layout.addWidget(self.value)
        layout.addWidget(self.sub)

    def set(self, value: str, sub: str = "") -> None:
        self.value.setText(value)
        self.sub.setText(sub)


def _style_axes(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT_MUTED, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _chart(title: str) -> tuple[QFrame, Figure, FigureCanvasQTAgg]:
    frame = QFrame()
    frame.setObjectName("tile")
    figure = Figure(facecolor=SURFACE, layout="constrained")
    canvas = FigureCanvasQTAgg(figure)
    canvas.setMinimumHeight(280)
    heading = QLabel(title)
    heading.setStyleSheet(f"color: {TEXT}; font-weight: 600;")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.addWidget(heading)
    layout.addWidget(canvas, 1)
    return frame, figure, canvas


class DashboardView(QWidget):
    def __init__(self, conn: sqlite3.Connection, *, language: str):
        super().__init__()
        self._conn = conn
        self._language = language
        self.setStyleSheet(TILE_STYLE)
        self._growth = None
        self._hover = None

        self.tile_words = StatTile("Words")
        self.tile_due = StatTile("Due today")
        self.tile_mastered = StatTile("Mastered")
        self.tile_accuracy = StatTile("First-try accuracy")
        self.tile_streak = StatTile("Daily streak")
        tiles = QHBoxLayout()
        for tile in (self.tile_words, self.tile_due, self.tile_mastered,
                     self.tile_accuracy, self.tile_streak):
            tiles.addWidget(tile, 1)

        growth_frame, self.growth_fig, self.growth_canvas = _chart("Vocabulary growth")
        dist_frame, self.dist_fig, self.dist_canvas = _chart("Cards by review interval")
        self.growth_canvas.mpl_connect("motion_notify_event", self._on_hover)
        charts = QHBoxLayout()
        charts.addWidget(growth_frame, 3)
        charts.addWidget(dist_frame, 2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE_MARGINS)
        layout.setSpacing(14)
        layout.addWidget(page_header("Progress", "How your vocabulary is growing and sticking."))
        layout.addLayout(tiles)
        layout.addLayout(charts, 1)

    def set_language(self, language: str) -> None:
        self._language = language

    def refresh(self) -> None:
        data = dashboard_service.load(self._conn, date.today(), language=self._language)
        by_lang = " · ".join(f"{target_name(code)} {n}"
                             for code, n in data.words_by_language.items())
        self.tile_words.set(str(data.total_words), by_lang)
        self.tile_due.set(str(data.due_today),
                          "quiz done today" if data.completed_today else
                          ("open Quiz to review" if data.due_today else "nothing waiting"))
        scheduled = sum(data.distribution.values())
        self.tile_mastered.set(str(data.mastered), f"of {scheduled} scheduled cards")
        correct, total = data.accuracy_counts
        self.tile_accuracy.set("—" if data.accuracy_30d is None else f"{data.accuracy_30d}%",
                               f"last 30 days · {correct}/{total}" if total else "no reviews yet")
        days = "day" if data.current_streak == 1 else "days"
        self.tile_streak.set(f"{data.current_streak} {days}", f"longest {data.longest_streak}")
        self._draw_growth(data.growth)
        self._draw_distribution(data.distribution)

    # ---------- charts ----------

    def _draw_growth(self, growth) -> None:
        self._growth = growth
        fig = self.growth_fig
        fig.clear()
        ax = fig.add_subplot()
        _style_axes(ax)
        if not growth.days:
            ax.set_xticks([])
            ax.set_yticks([])
            ax.text(0.5, 0.5, "Capture your first word to start this chart",
                    color=TEXT_MUTED, ha="center", va="center", transform=ax.transAxes)
            self.growth_canvas.draw_idle()
            return
        series = (("captured", "Captured", growth.captured),
                  ("reached", "Reached weekly", growth.reached_weekly),
                  ("mastered", "Mastered", growth.mastered))
        for key, label, values in series:  # nested areas, largest drawn first
            color = SERIES[key]
            ax.fill_between(growth.days, values, step="post", color=color, alpha=0.18, linewidth=0)
            ax.step(growth.days, values, where="post", color=color, linewidth=2,
                    label=f"{label} ({values[-1]})")
            if len(growth.days) == 1:
                ax.plot(growth.days, values, "o", color=color, markersize=8)
        ax.set_ylim(bottom=0, top=max(1, max(growth.captured)) * 1.15)
        if len(growth.days) < 7:  # a few days of data: show a one-week window, not years
            ax.set_xlim(growth.days[0] - timedelta(days=1), growth.days[0] + timedelta(days=6))
        ax.yaxis.get_major_locator().set_params(integer=True)
        locator = mdates.AutoDateLocator(minticks=3, maxticks=7)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, show_offset=False))
        legend = ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False,
                           fontsize=8, borderaxespad=0.2)
        for text in legend.get_texts():
            text.set_color(TEXT)
        self._hover_line = ax.axvline(growth.days[0], color=TEXT_MUTED, linewidth=1, visible=False)
        self._hover = ax.annotate("", xy=(0, 0), xytext=(10, -10), textcoords="offset points",
                                  va="top", fontsize=8, color=TEXT, visible=False,
                                  bbox={"boxstyle": "round,pad=0.5", "fc": RAISED, "ec": GRID})
        self._growth_ax = ax
        self.growth_canvas.draw_idle()

    def _on_hover(self, event) -> None:
        if self._growth is None or not self._growth.days or self._hover is None:
            return
        if event.inaxes is not getattr(self, "_growth_ax", None) or event.xdata is None:
            if self._hover.get_visible():
                self._hover.set_visible(False)
                self._hover_line.set_visible(False)
                self.growth_canvas.draw_idle()
            return
        day = mdates.num2date(event.xdata).date()
        days = self._growth.days
        index = min(range(len(days)), key=lambda i: abs((days[i] - day).days))
        g = self._growth
        self._hover_line.set_xdata([days[index], days[index]])
        self._hover.xy = (mdates.date2num(days[index]), event.ydata)
        self._hover.set_text(f"{days[index]:%d %b %Y}\nCaptured {g.captured[index]}\n"
                             f"Reached weekly {g.reached_weekly[index]}\nMastered {g.mastered[index]}")
        # keep the tooltip inside the plot on the right half
        right_half = index > len(days) / 2
        self._hover.set_position((-10, -10) if right_half else (10, -10))
        self._hover.set_ha("right" if right_half else "left")
        self._hover.set_visible(True)
        self._hover_line.set_visible(True)
        self.growth_canvas.draw_idle()

    def _draw_distribution(self, distribution: dict[str, int]) -> None:
        fig = self.dist_fig
        fig.clear()
        ax = fig.add_subplot()
        _style_axes(ax)
        labels = list(distribution)
        values = list(distribution.values())
        bars = ax.bar(labels, values, width=0.6, color=BAR_COLOR)
        ax.bar_label(bars, labels=[str(v) for v in values], padding=3, color=TEXT, fontsize=9)
        ax.set_ylim(0, max(1, max(values)) * 1.2)
        ax.set_yticks([])
        ax.grid(False)
        self.dist_canvas.draw_idle()
