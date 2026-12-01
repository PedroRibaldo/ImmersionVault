"""Leitner scheduling: 3 correct reviews per box. Pure functions: no Qt, no DB, 'today' injected."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

INTERVAL_DAYS: dict[int, int] = {1: 1, 2: 3, 3: 7}
MAX_BOX = 3
PROMOTE_AFTER = 3     # correct reviews needed in Box 1 or 2 before moving up
MASTERED_STREAK = 3   # correct reviews in Box 3 that make a card "mastered"


@dataclass(frozen=True)
class SrsState:
    entry_id: int
    box: int
    due_date: date
    box_streak: int = 0   # correct reviews since the card entered its current box
    last_reviewed: date | None = None


def new_state(entry_id: int, today: date) -> SrsState:
    return SrsState(entry_id=entry_id, box=1, due_date=today)


def is_due(state: SrsState, today: date) -> bool:
    return state.due_date <= today


def is_mastered(state: SrsState) -> bool:
    return state.box == MAX_BOX and state.box_streak >= MASTERED_STREAK


def apply_answer(state: SrsState, correct: bool, today: date) -> SrsState:
    """One review (a card's result for one day) -> the next state."""
    if not correct:
        return replace(state, box=1, box_streak=0, last_reviewed=today,
                       due_date=today + timedelta(days=INTERVAL_DAYS[1]))
    box, streak = state.box, state.box_streak + 1
    if box < MAX_BOX and streak >= PROMOTE_AFTER:
        box, streak = box + 1, 0
    return replace(state, box=box, box_streak=streak, last_reviewed=today,
                   due_date=today + timedelta(days=INTERVAL_DAYS[box]))
