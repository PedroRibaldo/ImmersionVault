"""Pure dashboard statistics (no Qt, no DB). Everything is derived from logged data."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from immersionvault.srs.scheduler import MASTERED_STREAK, SrsState, apply_answer, is_mastered

BOX_LABELS = ("Daily", "Every 3 days", "Weekly", "Mastered")


def streaks(days: set[date], today: date) -> tuple[int, int]:
    """(current, longest) runs of consecutive completed quiz days.

    Today not being done yet doesn't break the current streak: it counts back from
    yesterday in that case.
    """
    if not days:
        return 0, 0
    cursor = today if today in days else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    longest, run, previous = 0, 0, None
    for day in sorted(days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return current, longest


def accuracy(correct: int, total: int) -> int | None:
    """Rounded percentage, or None when there were no first attempts."""
    return round(100 * correct / total) if total else None


@dataclass(frozen=True)
class GrowthSeries:
    days: list[date]
    captured: list[int]        # entries captured so far
    reached_weekly: list[int]  # entries that have ever reached Box 3
    mastered: list[int]        # entries mastered as of that day


def growth_series(created: dict[int, date], answers: list[tuple[int, date, bool]],
                  today: date) -> GrowthSeries:
    """Replay first-attempt answers through the scheduler to rebuild history per day.

    created: entry_id -> capture date. answers: (entry_id, day, correct), first attempts only.
    All of a card's answers on one day form a single review, correct only if every one was.
    (A manual "Reset to Box 1" isn't logged, so history can differ slightly after one.)
    """
    if not created:
        return GrowthSeries([], [], [], [])
    reached_on: dict[int, date] = {}
    mastery_events: dict[int, list[tuple[date, bool]]] = {}
    states = {eid: SrsState(eid, 1, day) for eid, day in created.items()}
    daily: dict[tuple[int, date], bool] = {}
    for eid, day, correct in answers:
        daily[(eid, day)] = daily.get((eid, day), True) and correct
    for (eid, day), correct in sorted(daily.items(), key=lambda item: item[0][1]):
        if eid not in states:
            continue
        states[eid] = apply_answer(states[eid], correct, day)
        if states[eid].box == 3:
            reached_on.setdefault(eid, day)
        mastery_events.setdefault(eid, []).append((day, is_mastered(states[eid])))

    start = min(created.values())
    days = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    captured, reached, mastered = [], [], []
    for day in days:
        captured.append(sum(1 for c in created.values() if c <= day))
        reached.append(sum(1 for r in reached_on.values() if r <= day))
        count = 0
        for events in mastery_events.values():
            latest = None
            for event_day, flag in events:
                if event_day <= day:
                    latest = flag
            count += bool(latest)
        mastered.append(count)
    return GrowthSeries(days, captured, reached, mastered)


def box_distribution(rows: list[tuple[int, int]]) -> dict[str, int]:
    """rows: (box, box_streak) per scheduled card -> counts per label (mastered split out)."""
    counts = dict.fromkeys(BOX_LABELS, 0)
    for box, streak in rows:
        if box == 3 and streak >= MASTERED_STREAK:
            counts["Mastered"] += 1
        else:
            counts[BOX_LABELS[box - 1]] += 1
    return counts
