"""Modified Leitner scheduling. Pure functions: no Qt, no DB, 'today' injected."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

INTERVAL_DAYS: dict[int, int] = {1: 1, 2: 3, 3: 7}
MAX_BOX = 3
MASTERED_STREAK = 3


@dataclass(frozen=True)
class SrsState:
    entry_id: int
    box: int
    due_date: date
    weekly_streak: int = 0
    last_reviewed: date | None = None


def new_state(entry_id: int, today: date) -> SrsState:
    return SrsState(entry_id=entry_id, box=1, due_date=today)


def is_due(state: SrsState, today: date) -> bool:
    return state.due_date <= today


def is_mastered(state: SrsState) -> bool:
    return state.box == MAX_BOX and state.weekly_streak >= MASTERED_STREAK


def apply_answer(state: SrsState, correct: bool, today: date) -> SrsState:
    if not correct:
        return replace(
            state, box=1, weekly_streak=0, last_reviewed=today,
            due_date=today + timedelta(days=INTERVAL_DAYS[1]),
        )
    if state.box < MAX_BOX:
        box = state.box + 1
        return replace(
            state, box=box, weekly_streak=0, last_reviewed=today,
            due_date=today + timedelta(days=INTERVAL_DAYS[box]),
        )
    return replace(
        state, weekly_streak=state.weekly_streak + 1, last_reviewed=today,
        due_date=today + timedelta(days=INTERVAL_DAYS[MAX_BOX]),
    )
