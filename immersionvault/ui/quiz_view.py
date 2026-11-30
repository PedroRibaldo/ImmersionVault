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
    QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from immersionvault import quiz_service
from immersionvault.audio import AudioPlayer
from immersionvault.db import repo
from immersionvault.srs.session import QuizCard, QuizSession
from immersionvault.text_utils import find_term_spans, highlight_html
from immersionvault.ui.theme import ACCENT

MUTED = "#8b929c"
SECONDS_PER_CARD = 12

MODE_INFO = {
    "listen": ("🎧  LISTEN", "Listen, then recall what it means."),
    "context": ("📖  CONTEXT", "What does the highlighted word mean here?"),
    "flashcard": ("🃏  FLASHCARD", "What does this mean?"),
}


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def prompt_html(card: QuizCard) -> str:
    """The question side of a card. Listen mode shows no text at all."""
    if card.mode == "listen":
        return '<div style="font-size:42pt">🔊</div>'
    if card.mode == "context" and card.sentence:
        body = f'<div style="font-size:20pt">{highlight_html(card.sentence, card.term, ACCENT)}</div>'
        if not find_term_spans(card.sentence, card.term):
            body += f'<div style="color:{MUTED}; font-size:11pt">focus: {_esc(card.term)}</div>'
        return body
    return f'<div style="font-size:30pt; font-weight:600">{_esc(card.term)}</div>'


def answer_html(card: QuizCard) -> str:
    """The revealed side: term, meaning, notes, and the sentence with its translation."""
    parts = [
        f'<div style="font-size:22pt; font-weight:600; color:{ACCENT}">{_esc(card.term)}</div>',
        f'<div style="font-size:15pt; margin-top:6px">{_esc(card.meaning_pt)}</div>',
    ]
    if card.grammar_notes:
        parts.append(f'<div style="color:{MUTED}; font-size:10pt; margin-top:4px">'
                     f"{_esc(card.grammar_notes)}</div>")
    if card.sentence:
        parts.append(f'<div style="font-size:13pt; margin-top:14px">'
                     f"{highlight_html(card.sentence, card.term, ACCENT)}</div>")
        if card.sentence_translation:
            parts.append(f'<div style="color:{MUTED}; font-style:italic">'
                         f"{_esc(card.sentence_translation)}</div>")
    return "".join(parts)


def _button(text: str, slot, primary: bool = False) -> QPushButton:
    button = QPushButton(text)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Space/arrows must reach the shortcuts
    if primary:
        button.setObjectName("primary")
    button.clicked.connect(slot)
    return button


def _rich_label(font_pt: int | None = None) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if font_pt:
        label.setStyleSheet(f"font-size: {font_pt}pt;")
    return label


class QuizView(QWidget):
    def __init__(self, conn: sqlite3.Connection, audio_dir: Path, player: AudioPlayer,
                 on_progress: Callable[[], None]):
        super().__init__()
        self._conn = conn
        self._audio_dir = audio_dir
        self._player = player
        self._on_progress = on_progress
        self._session: QuizSession | None = None
        self._today = date.today()
        self._revealed = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_start_page())
        self._pages.addWidget(self._build_card_page())
        self._pages.addWidget(self._build_finish_page())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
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
        self.start_title = _rich_label(26)
        self.start_detail = _rich_label(11)
        self.start_detail.setStyleSheet(f"color: {MUTED}; font-size: 11pt;")
        self.start_button = _button("Start quiz  (Enter)", self._start, primary=True)
        self.start_button.setMinimumWidth(220)
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(self.start_title)
        layout.addWidget(self.start_detail)
        layout.addSpacing(18)
        layout.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(2)
        return page

    def _build_card_page(self) -> QWidget:
        page = QWidget()
        self.progress = QLabel()
        self.progress.setStyleSheet(f"color: {MUTED};")
        self.mode_label = QLabel()
        self.mode_label.setStyleSheet(f"color: {ACCENT}; font-weight: 600; letter-spacing: 1px;")
        self.instruction = QLabel()
        self.instruction.setStyleSheet(f"color: {MUTED};")
        top = QHBoxLayout()
        top.addWidget(self.mode_label)
        top.addWidget(self.instruction, 1)
        top.addWidget(self.progress)

        self.prompt = _rich_label()
        self.answer = _rich_label()

        self.replay_button = _button("▶ Replay  (R)", lambda: self._play("normal"))
        self.slow_button = _button("🐢 Slow  (S)", lambda: self._play("slow"))
        self.word_button = _button("▶ Word", self._play_term)
        audio_row = QHBoxLayout()
        audio_row.addStretch(1)
        for button in (self.replay_button, self.slow_button, self.word_button):
            audio_row.addWidget(button)
        audio_row.addStretch(1)

        self.show_button = _button("Show answer  (Space)", self._reveal, primary=True)
        self.missed_button = _button("←  Missed it", lambda: self._answer(False))
        self.got_button = _button("Got it  →", lambda: self._answer(True), primary=True)
        for button in (self.show_button, self.missed_button, self.got_button):
            button.setMinimumWidth(180)
        actions = QHBoxLayout()
        actions.addStretch(1)
        for button in (self.show_button, self.missed_button, self.got_button):
            actions.addWidget(button)
        actions.addStretch(1)

        layout = QVBoxLayout(page)
        layout.addLayout(top)
        layout.addStretch(1)
        layout.addWidget(self.prompt)
        layout.addSpacing(10)
        layout.addLayout(audio_row)
        layout.addSpacing(10)
        layout.addWidget(self.answer)
        layout.addStretch(1)
        layout.addLayout(actions)
        return page

    def _build_finish_page(self) -> QWidget:
        page = QWidget()
        self.finish_title = _rich_label(26)
        self.finish_detail = _rich_label(12)
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(self.finish_title)
        layout.addWidget(self.finish_detail)
        layout.addSpacing(18)
        layout.addWidget(_button("Back", self.refresh), 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(2)
        return page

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
        due = repo.count_due(self._conn, self._today)
        if due:
            minutes = max(1, round(due * SECONDS_PER_CARD / 60))
            self.start_title.setText(f"{due} card{'s' if due != 1 else ''} due today")
            self.start_detail.setText(f"About {minutes} min · self-graded · missed cards come back "
                                      "at the end of the session")
        else:
            if repo.count_scheduled(self._conn):  # an empty vault doesn't earn streak days
                repo.mark_quiz_day_completed(self._conn, self._today)
            self.start_title.setText("Nothing due right now 🎉")
            self.start_detail.setText("Capture new words while you watch: Ctrl+Shift+Space")
        self.start_button.setEnabled(bool(due))
        self._pages.setCurrentIndex(0)

    def _start(self) -> None:
        self._today = date.today()
        self._session = quiz_service.build_session(self._conn, self._audio_dir, self._today)
        if self._session.done:
            self.refresh()
            return
        self._pages.setCurrentIndex(1)
        self._show_question()
        self.setFocus()

    def _show_question(self) -> None:
        card = self._session.current
        self._revealed = False
        title, instruction = MODE_INFO[card.mode]
        self.mode_label.setText(title)
        self.instruction.setText(f"   {instruction}")
        retries = self._session.retries_waiting
        self.progress.setText(f"{self._session.cleared} / {self._session.total_cards} done"
                              + (f" · {retries} to retry" if retries else ""))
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

    def _answer(self, correct: bool) -> None:
        if not self._revealed or self._session is None or self._session.done:
            return
        result = self._session.answer(correct)
        quiz_service.record_answer(self._conn, result, self._today)
        self._player.stop()
        if self._session.done:
            repo.mark_quiz_day_completed(self._conn, self._today)
            self._show_finish()
        else:
            self._show_question()
        self._on_progress()

    def _show_finish(self) -> None:
        s = self._session
        accuracy = round(100 * s.first_try_correct / s.first_try_total) if s.first_try_total else 0
        self.finish_title.setText("Session complete ✓")
        self.finish_detail.setText(
            f"{s.total_cards} card{'s' if s.total_cards != 1 else ''} reviewed · "
            f"first-try accuracy <b>{accuracy}%</b> ({s.first_try_correct}/{s.first_try_total})")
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
