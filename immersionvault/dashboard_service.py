"""Collects everything the dashboard shows. Qt-free; all values derived from the tables."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from immersionvault import stats
from immersionvault.db import repo

ACCURACY_WINDOW_DAYS = 30


@dataclass(frozen=True)
class DashboardData:
    words_by_language: dict[str, int]
    total_words: int
    due_today: int
    mastered: int
    accuracy_30d: int | None
    accuracy_counts: tuple[int, int]
    current_streak: int
    longest_streak: int
    completed_today: bool
    growth: stats.GrowthSeries
    distribution: dict[str, int]


def load(conn: sqlite3.Connection, today: date, *, language: str) -> DashboardData:
    by_language = repo.words_per_language(conn)
    distribution = stats.box_distribution(repo.srs_box_rows(conn, language=language))
    correct, total = repo.first_try_counts(
        conn, today - timedelta(days=ACCURACY_WINDOW_DAYS - 1), language=language)
    days = repo.completed_quiz_days(conn, language=language)
    current, longest = stats.streaks(days, today)
    return DashboardData(
        words_by_language=by_language,
        total_words=by_language.get(language, 0),
        due_today=repo.count_due(conn, today, language=language),
        mastered=distribution["Mastered"],
        accuracy_30d=stats.accuracy(correct, total),
        accuracy_counts=(correct, total),
        current_streak=current,
        longest_streak=longest,
        completed_today=today in days,
        growth=stats.growth_series(repo.created_dates(conn, language=language),
                                   repo.first_attempt_answers(conn, language=language), today),
        distribution=distribution,
    )
