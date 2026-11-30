"""One quiz session: a queue where missed cards go to the back until answered correctly.

Pure logic (no Qt, no DB). Only the first attempt at each card counts for scheduling
and for first-try accuracy; in-session retries just clear the card from today's queue.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class QuizCard:
    entry_id: int
    mode: str                         # "listen" | "context" | "flashcard"
    term: str
    meaning_native: str
    grammar_notes: str
    sentence: str | None              # context sentence, or an example when none was captured
    sentence_translation: str | None  # only known for Gemini examples
    sentence_audio: dict[str, Path] = field(default_factory=dict)  # speed -> file
    term_audio: dict[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class AnswerResult:
    entry_id: int
    quiz_mode: str
    correct: bool
    first_attempt: bool


class QuizSession:
    def __init__(self, cards: list[QuizCard]):
        self._queue: deque[QuizCard] = deque(cards)
        self._attempted: set[int] = set()
        self._pending_retry: set[int] = set()
        self.total_cards = len(cards)
        self.cleared = 0
        self.first_try_total = 0
        self.first_try_correct = 0

    @property
    def current(self) -> QuizCard | None:
        return self._queue[0] if self._queue else None

    @property
    def done(self) -> bool:
        return not self._queue

    def queue_snapshot(self) -> list[QuizCard]:
        """Cards still to answer, in order (retries included)."""
        return list(self._queue)

    @property
    def retries_waiting(self) -> int:
        return len(self._pending_retry)

    def answer(self, correct: bool) -> AnswerResult:
        if not self._queue:
            raise RuntimeError("the session is already finished")
        card = self._queue.popleft()
        first = card.entry_id not in self._attempted
        self._attempted.add(card.entry_id)
        if first:
            self.first_try_total += 1
            self.first_try_correct += int(correct)
        if correct:
            self.cleared += 1
            self._pending_retry.discard(card.entry_id)
        else:
            self._pending_retry.add(card.entry_id)
            self._queue.append(card)
        return AnswerResult(card.entry_id, card.mode, correct, first)
