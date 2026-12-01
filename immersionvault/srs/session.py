"""One quiz session: a queue of prompts where missed prompts go to the back until answered.

Pure logic (no Qt, no DB). A card can have several prompts (Box 1 and 2 cards get two).
Each prompt has its own first attempt; the card's result for the day (`card_outcome`) is
False as soon as any first attempt is missed, and True once every prompt's first attempt
was correct. Only that outcome moves the card between boxes.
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
    sentence: str | None              # the pool sentence chosen for this prompt
    sentence_translation: str | None  # only known for Gemini examples
    sentence_audio: dict[str, Path] = field(default_factory=dict)  # speed -> file
    term_audio: dict[str, Path] = field(default_factory=dict)
    prompt_index: int = 0             # 0 or 1
    prompts_for_card: int = 1         # 1 or 2


@dataclass(frozen=True)
class AnswerResult:
    entry_id: int
    quiz_mode: str
    correct: bool
    first_attempt: bool
    card_outcome: bool | None = None  # set once, when the card's day is decided


class QuizSession:
    def __init__(self, cards: list[QuizCard], *, practice: bool = False):
        self.practice = practice
        self._queue: deque[QuizCard] = deque(cards)
        self._attempted: set[tuple[int, int]] = set()
        self._pending_retry: set[tuple[int, int]] = set()
        self._unanswered: dict[int, set[int]] = {}
        for c in cards:
            self._unanswered.setdefault(c.entry_id, set()).add(c.prompt_index)
        self._decided: set[int] = set()
        self.total_prompts = len(cards)
        self.total_cards = len(self._unanswered)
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
        """Prompts still to answer, in order (retries included)."""
        return list(self._queue)

    @property
    def retries_waiting(self) -> int:
        return len(self._pending_retry)

    def answer(self, correct: bool) -> AnswerResult:
        if not self._queue:
            raise RuntimeError("the session is already finished")
        card = self._queue.popleft()
        key = (card.entry_id, card.prompt_index)
        first = key not in self._attempted
        self._attempted.add(key)
        outcome = None
        if first:
            self.first_try_total += 1
            self.first_try_correct += int(correct)
            outcome = self._card_outcome(card, correct)
        if correct:
            self.cleared += 1
            self._pending_retry.discard(key)
        else:
            self._pending_retry.add(key)
            self._queue.append(card)
        return AnswerResult(card.entry_id, card.mode, correct, first, outcome)

    def skip_current(self) -> None:
        """Drop the current prompt without grading it (its card was deleted mid-session)."""
        card = self._queue.popleft()
        self._pending_retry.discard((card.entry_id, card.prompt_index))
        self.cleared += 1

    def _card_outcome(self, card: QuizCard, correct: bool) -> bool | None:
        if card.entry_id in self._decided:
            return None
        unanswered = self._unanswered[card.entry_id]
        unanswered.discard(card.prompt_index)
        if not correct or not unanswered:
            self._decided.add(card.entry_id)
            return correct
        return None
