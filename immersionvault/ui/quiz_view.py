"""Daily quiz page: start screen -> cards (prompt, reveal, self-grade) -> summary."""
from __future__ import annotations

import html
import sqlite3
from datetime import date
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from immersionvault import quiz_service
from immersionvault.audio import AudioPlayer
from immersionvault.db import repo
from immersionvault.srs.session import QuizCard, QuizSession
from immersionvault.text_utils import find_term_spans, highlight_html
from immersionvault.ui.theme import (
    ACCENT, BORDER_STRONG, MUTED, SURFACE_2, TEXT, Glyph, glyph_html, glyph_icon, label,
)

SECONDS_PER_CARD = 20   # Box 1-2 cards are asked twice
CARD_MAX_WIDTH = 760

MODE_INFO = {
    "listen": ("LISTEN", "Listen, then recall what it means."),
    "context": ("CONTEXT", "What does the highlighted word mean here?"),
    "flashcard": ("FLASHCARD", "What does this mean?"),
}


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _kbd(key: str) -> str:
    return (f'<span style="background:{SURFACE_2}; color:{TEXT}; border:1px solid {BORDER_STRONG};">'
            f"&nbsp;{_esc(key)}&nbsp;</span>")


def key_legend_html(items: list[tuple[str, str]]) -> str:
    """Keyboard legend: [("Space", "show answer"), ...] -> rich text."""
    return "&nbsp;&nbsp;&nbsp;&nbsp;".join(f"{_kbd(key)}&nbsp;{_esc(action)}" for key, action in items)


def prompt_html(card: QuizCard) -> str:
    """The question side of a card. Listen mode shows no text at all."""
    if card.mode == "listen":
        return f"<div>{glyph_html(Glyph.VOLUME, ACCENT, 40)}</div>"
    if card.mode == "context" and card.sentence:
        body = f'<div style="font-size:21pt">{highlight_html(card.sentence, card.term, ACCENT)}</div>'
        if not find_term_spans(card.sentence, card.term):
            body += f'<div style="color:{MUTED}; font-size:11pt">focus: {_esc(card.term)}</div>'
        return body
    return f'<div style="font-size:30pt; font-weight:600">{_esc(card.term)}</div>'


def answer_html(card: QuizCard) -> str:
    """The revealed side: term, meaning, notes, and the sentence with its translation."""
    parts = [
        f'<div style="font-size:22pt; font-weight:600; color:{ACCENT}">{_esc(card.term)}</div>',
        f'<div style="font-size:16pt; margin-top:6px">{_esc(card.meaning_native)}</div>',
    ]
    if card.grammar_notes:
        parts.append(f'<div style="color:{MUTED}; font-size:10pt; margin-top:6px">'
                     f"{_esc(card.grammar_notes)}</div>")
    if card.sentence:
        parts.append(f'<div style="font-size:13pt; margin-top:18px">'
                     f"{highlight_html(card.sentence, card.term, ACCENT)}</div>")
        if card.sentence_translation:
            parts.append(f'<div style="color:{MUTED}; font-style:italic; margin-top:2px">'
                         f"{_esc(card.sentence_translation)}</div>")
    return "".join(parts)


def _button(text: str, slot, primary: bool = False, glyph: str | None = None) -> QPushButton:
    button = QPushButton(text)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Space/arrows must reach the shortcuts
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        button.setObjectName("primary")
    if glyph:
        button.setIcon(glyph_icon(glyph, TEXT, size=16))
    button.clicked.connect(slot)
    return button


def _rich_label(font_pt: float | None = None, color: str | None = None) -> QLabel:
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.RichText)
    widget.setWordWrap(True)
    widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    style = []
    if font_pt:
        style.append(f"font-size: {font_pt}pt;")
    if color:
        style.append(f"color: {color};")
    if style:
        widget.setStyleSheet(" ".join(style))
    return widget


def _centered(widget: QWidget, max_width: int = CARD_MAX_WIDTH) -> QHBoxLayout:
    widget.setMaximumWidth(max_width)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(widget, 100)
    row.addStretch(1)
    return row


class QuizView(QWidget):
    def __init__(self, conn: sqlite3.Connection, audio_dir: Path, player: AudioPlayer,
                 on_progress: Callable[[], None], *, language: str):
        super().__init__()
        self._conn = conn
        self._language = language
        self._audio_dir = audio_dir
        self._player = player
        self._on_progress = on_progress
        self._session: QuizSession | None = None
        self._today = date.today()
        self._revealed = False
        self._hotkey = "Ctrl+Shift+Space"
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_start_page())
        self._pages.addWidget(self._build_card_page())
        self._pages.addWidget(self._build_finish_page())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 26, 40, 22)
        layout.addWidget(self._pages)

        for key, slot in (("Space", self._on_space), ("Right", lambda: self._answer(True)),
                          ("Left", lambda: self._answer(False)), ("R", lambda: self._play("normal")),
                          ("S", lambda: self._play("slow")), ("Return", self._on_enter)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(slot)

    # ---------- page construction ----------

    def _build_start_page(self) -> QWidget:
        page = QWidget()
        self.start_icon = _rich_label()
        self.start_title = _rich_label(24)
        self.start_detail = _rich_label(11, MUTED)
        self.start_button = _button("Start quiz", self._start, primary=True)
        self.start_button.setMinimumSize(220, 40)
        self.practice_button = _button("Practice more", self._start_practice)
        self.practice_button.setMinimumSize(220, 36)
        self.start_hint = _rich_label(9, MUTED)
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(self.start_icon)
        layout.addSpacing(8)
        layout.addWidget(self.start_title)
        layout.addSpacing(4)
        layout.addWidget(self.start_detail)
        layout.addSpacing(22)
        layout.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(8)
        layout.addWidget(self.practice_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(8)
        layout.addWidget(self.start_hint)
        layout.addStretch(2)
        return page

    def _build_card_page(self) -> QWidget:
        page = QWidget()
        self.mode_label = label("", "pill")
        self.instruction = label("", "pageSubtitle")
        self.progress = label("", "hint")
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.mode_label)
        top.addWidget(self.instruction, 1)
        top.addWidget(self.progress)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.practice_label = label("PRACTICE · doesn't affect your schedule", "hint")
        self.practice_label.setVisible(False)
        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(10)
        header_layout.addLayout(top)
        header_layout.addWidget(self.progress_bar)
        header_layout.addWidget(self.practice_label)

        self.prompt = _rich_label()
        self.answer = _rich_label()
        self.replay_button = _button("Replay", lambda: self._play("normal"), glyph=Glyph.PLAY)
        self.slow_button = _button("Slow", lambda: self._play("slow"))
        self.word_button = _button("Word", self._play_term, glyph=Glyph.VOLUME)
        audio_row = QHBoxLayout()
        audio_row.addStretch(1)
        for button in (self.replay_button, self.slow_button, self.word_button):
            audio_row.addWidget(button)
        audio_row.addStretch(1)

        card = QFrame()
        card.setObjectName("card")
        card.setMinimumHeight(330)  # same size before and after reveal: no layout jump
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 28, 32, 24)
        card_layout.addStretch(1)
        card_layout.addWidget(self.prompt)
        card_layout.addWidget(self.answer)
        card_layout.addSpacing(16)
        card_layout.addLayout(audio_row)
        card_layout.addStretch(1)

        self.show_button = _button("Show answer", self._reveal, primary=True)
        self.missed_button = _button("←  Missed it", lambda: self._answer(False))
        self.got_button = _button("Got it  →", lambda: self._answer(True), primary=True)
        for button in (self.show_button, self.missed_button, self.got_button):
            button.setMinimumSize(180, 40)
        actions = QHBoxLayout()
        actions.setSpacing(12)
        actions.addStretch(1)
        for button in (self.show_button, self.missed_button, self.got_button):
            actions.addWidget(button)
        actions.addStretch(1)
        self.legend = _rich_label(9, MUTED)

        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(_centered(header))
        layout.addStretch(1)
        layout.addLayout(_centered(card))
        layout.addSpacing(20)
        layout.addLayout(actions)
        layout.addSpacing(10)
        layout.addWidget(self.legend)
        layout.addStretch(1)
        return page

    def _build_finish_page(self) -> QWidget:
        page = QWidget()
        icon = _rich_label()
        icon.setText(glyph_html(Glyph.CHECK, ACCENT, 34))
        self.finish_title = _rich_label(24)
        self.finish_detail = _rich_label(12, MUTED)
        done = _button("Done", self.refresh, primary=True)
        done.setMinimumSize(160, 40)
        self.finish_practice_button = _button("Practice more", self._start_practice)
        self.finish_practice_button.setMinimumSize(160, 40)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.addStretch(1)
        buttons.addWidget(done)
        buttons.addWidget(self.finish_practice_button)
        buttons.addStretch(1)
        hint = _rich_label(9, MUTED)
        hint.setText(key_legend_html([("Enter", "back")]))
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(icon)
        layout.addSpacing(8)
        layout.addWidget(self.finish_title)
        layout.addSpacing(4)
        layout.addWidget(self.finish_detail)
        layout.addSpacing(22)
        layout.addLayout(buttons)
        layout.addSpacing(8)
        layout.addWidget(hint)
        layout.addStretch(2)
        return page

    def set_capture_hotkey(self, hotkey: str) -> None:
        self._hotkey = hotkey
        if self._pages.currentIndex() == 0:
            self.refresh()

    def set_language(self, language: str) -> None:
        """Switch decks. An unfinished session is dropped; answers already given are saved."""
        self._language = language
        self._session = None
        self._player.stop()
        self.refresh()

    # ---------- state ----------

    @property
    def has_active_session(self) -> bool:
        return self._session is not None and not self._session.done

    def refresh(self) -> None:
        """Show the start page with today's due count (no-op while a session is running)."""
        if self.has_active_session:
            return
        self._session = None
        self._today = date.today()
        due = repo.count_due(self._conn, self._today, language=self._language)
        scheduled = repo.count_scheduled(self._conn, language=self._language)
        if due:
            minutes = max(1, round(due * SECONDS_PER_CARD / 60))
            self.start_icon.setText(glyph_html(Glyph.QUIZ, ACCENT, 34))
            self.start_title.setText(f"{due} card{'s' if due != 1 else ''} due today")
            self.start_detail.setText(f"About {minutes} min · you grade yourself · missed cards "
                                      "come back at the end")
            self.start_hint.setText(key_legend_html([("Enter", "start")]))
        else:
            if scheduled:  # an empty vault doesn't earn streak days
                repo.mark_quiz_day_completed(self._conn, self._today, language=self._language)
                self.start_title.setText("You're all caught up")
                self.start_icon.setText(glyph_html(Glyph.CHECK, ACCENT, 34))
            else:
                self.start_title.setText("Your vault is empty")
                self.start_icon.setText(glyph_html(Glyph.ADD, ACCENT, 34))
            self.start_detail.setText("Capture new words while you watch or read.<br>"
                                      "They show up here once they're due.")
            self.start_hint.setText(key_legend_html([(self._hotkey, "capture a word")]))
        self.start_button.setVisible(bool(due))
        self.start_button.setEnabled(bool(due))
        self.practice_button.setVisible(bool(scheduled))
        self._pages.setCurrentIndex(0)

    def _start(self) -> None:
        self._today = date.today()
        self._begin(quiz_service.build_session(self._conn, self._audio_dir, self._today,
                                               language=self._language))

    def _start_practice(self) -> None:
        self._today = date.today()
        self._begin(quiz_service.build_practice_session(self._conn, self._audio_dir, self._today,
                                                        language=self._language))

    def _begin(self, session: QuizSession) -> None:
        self._session = session
        if session.done:
            self.refresh()
            return
        self._pages.setCurrentIndex(1)
        self._advance()
        self.setFocus()

    def _advance(self) -> None:
        """Show the next prompt, skipping cards deleted mid-session, or finish."""
        s = self._session
        while not s.done and repo.get_entry(self._conn, s.current.entry_id) is None:
            s.skip_current()
        if not s.done:
            self._show_question()
            return
        if not s.practice:
            repo.mark_quiz_day_completed(self._conn, self._today, language=self._language)
        self._show_finish()

    def _show_question(self) -> None:
        card = self._session.current
        self._revealed = False
        title, instruction = MODE_INFO[card.mode]
        self.mode_label.setText(title)
        self.instruction.setText(instruction)
        s = self._session
        retries = s.retries_waiting
        self.progress.setText(f"{s.cleared} of {s.total_prompts} done"
                              + (f" · {retries} to retry" if retries else ""))
        self.progress_bar.setMaximum(s.total_prompts)
        self.progress_bar.setValue(s.cleared)
        self.practice_label.setVisible(s.practice)
        self.prompt.setText(prompt_html(card))
        self.prompt.setVisible(True)
        self.answer.clear()
        self.answer.setVisible(False)
        self._update_buttons()
        if card.mode == "listen":
            self._play("normal")

    def _reveal(self) -> None:
        if self._session is None or self._session.done or self._revealed:
            return
        self._revealed = True
        self.prompt.setVisible(False)
        self.answer.setText(answer_html(self._session.current))
        self.answer.setVisible(True)
        self._update_buttons()

    def _update_buttons(self) -> None:
        card = self._session.current
        has_audio = "normal" in card.sentence_audio
        self.replay_button.setVisible(has_audio and (card.mode == "listen" or self._revealed))
        self.slow_button.setVisible("slow" in card.sentence_audio
                                    and (card.mode == "listen" or self._revealed))
        self.word_button.setVisible(self._revealed and "normal" in card.term_audio)
        self.show_button.setVisible(not self._revealed)
        self.missed_button.setVisible(self._revealed)
        self.got_button.setVisible(self._revealed)
        audio_visible = card.mode == "listen" or self._revealed
        keys = [("←", "missed"), ("→", "got it")] if self._revealed else [("Space", "show answer")]
        if audio_visible and has_audio:
            keys.append(("R", "replay"))
        if audio_visible and "slow" in card.sentence_audio:
            keys.append(("S", "slow"))
        self.legend.setText(key_legend_html(keys))

    def _answer(self, correct: bool) -> None:
        if not self._revealed or self._session is None or self._session.done:
            return
        result = self._session.answer(correct)
        if not self._session.practice:
            quiz_service.record_answer(self._conn, result, self._today)
        self._player.stop()
        self._advance()
        self._on_progress()

    def _show_finish(self) -> None:
        s = self._session
        accuracy = round(100 * s.first_try_correct / s.first_try_total) if s.first_try_total else 0
        self.finish_title.setText("Practice complete" if s.practice else "Session complete")
        detail = (f"{s.total_cards} card{'s' if s.total_cards != 1 else ''} · "
                  f"{s.total_prompts} prompt{'s' if s.total_prompts != 1 else ''} · "
                  f"first-try accuracy <b style='color:{TEXT}'>{accuracy}%</b> "
                  f"({s.first_try_correct}/{s.first_try_total})")
        if s.practice:
            detail += "<br>Practice doesn't change your schedule."
        self.finish_detail.setText(detail)
        self.finish_practice_button.setVisible(
            repo.count_scheduled(self._conn, language=self._language) > 0)
        self._pages.setCurrentIndex(2)

    # ---------- keyboard & audio ----------

    def _on_space(self) -> None:
        if self._pages.currentIndex() == 1:
            self._reveal()

    def _on_enter(self) -> None:
        if self._pages.currentIndex() == 0 and self.start_button.isEnabled():
            self._start()
        elif self._pages.currentIndex() == 2:
            self.refresh()

    def _play(self, speed: str) -> None:
        if self._pages.currentIndex() != 1 or self._session is None or self._session.done:
            return
        card = self._session.current
        if card.mode != "listen" and not self._revealed:
            return  # don't give away the sentence audio before the answer
        path = card.sentence_audio.get(speed)
        if path is not None:
            self._player.play(path)

    def _play_term(self) -> None:
        if self._session and not self._session.done:
            path = self._session.current.term_audio.get("normal")
            if path is not None:
                self._player.play(path)
