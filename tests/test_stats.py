from datetime import date, timedelta

from immersionvault import stats

D = date(2026, 12, 10)


def d(n):
    return D + timedelta(days=n)


# ---------- streaks ----------

def test_streak_empty():
    assert stats.streaks(set(), D) == (0, 0)


def test_current_streak_counts_back_from_today():
    assert stats.streaks({d(0), d(-1), d(-2), d(-5)}, D) == (3, 3)


def test_today_not_done_yet_does_not_break_streak():
    assert stats.streaks({d(-1), d(-2)}, D) == (2, 2)


def test_missed_yesterday_breaks_current_but_keeps_longest():
    assert stats.streaks({d(-2), d(-3), d(-4), d(-5)}, D) == (0, 4)


# ---------- accuracy ----------

def test_first_try_accuracy():
    assert stats.accuracy(0, 0) is None
    assert stats.accuracy(2, 3) == 67


# ---------- growth ----------

def test_growth_counts_captured_per_day():
    g = stats.growth_series({1: d(-2), 2: d(-1), 3: d(-1)}, [], D)
    assert g.days == [d(-2), d(-1), d(0)]
    assert g.captured == [1, 3, 3]
    assert g.reached_weekly == [0, 0, 0] and g.mastered == [0, 0, 0]


def test_growth_replays_first_attempts_to_weekly_and_mastered():
    created = {1: d(-30)}
    answers = [(1, d(-30), True),   # box 2
               (1, d(-27), True),   # box 3 (reached weekly)
               (1, d(-20), True), (1, d(-13), True), (1, d(-6), True)]  # streak 3 -> mastered
    g = stats.growth_series(created, answers, D)
    idx = {day: i for i, day in enumerate(g.days)}
    assert g.reached_weekly[idx[d(-28)]] == 0
    assert g.reached_weekly[idx[d(-27)]] == 1
    assert g.mastered[idx[d(-7)]] == 0
    assert g.mastered[idx[d(-6)]] == 1
    assert g.mastered[-1] == 1


def test_growth_mastery_lost_after_a_miss_but_reached_weekly_stays():
    created = {1: d(-30)}
    answers = [(1, d(-30), True), (1, d(-27), True), (1, d(-20), True), (1, d(-13), True),
               (1, d(-6), True), (1, d(-1), False)]
    g = stats.growth_series(created, answers, D)
    assert g.mastered[-1] == 0
    assert g.reached_weekly[-1] == 1


def test_growth_ignores_answers_for_unknown_entries_and_empty_input():
    assert stats.growth_series({}, [], D).days == []
    g = stats.growth_series({1: d(0)}, [(99, d(0), True)], D)
    assert g.captured == [1]


# ---------- distribution ----------

def test_box_distribution():
    rows = [(1, 0), (1, 0), (2, 0), (3, 1), (3, 3), (3, 5)]
    assert stats.box_distribution(rows) == {"Daily": 2, "Every 3 days": 1, "Weekly": 1, "Mastered": 2}
