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


PATH = [d(-40), d(-39), d(-38),   # Box 1 x3 -> Box 2
        d(-35), d(-32), d(-29),   # Box 2 x3 -> Box 3 (reached weekly on d(-29))
        d(-22), d(-15), d(-8)]    # Box 3 x3 -> mastered on d(-8)


def test_growth_replays_first_attempts_to_weekly_and_mastered():
    g = stats.growth_series({1: d(-40)}, [(1, day, True) for day in PATH], D)
    idx = {day: i for i, day in enumerate(g.days)}
    assert g.reached_weekly[idx[d(-30)]] == 0
    assert g.reached_weekly[idx[d(-29)]] == 1
    assert g.mastered[idx[d(-9)]] == 0
    assert g.mastered[idx[d(-8)]] == 1
    assert g.mastered[-1] == 1


def test_growth_mastery_lost_after_a_miss_but_reached_weekly_stays():
    answers = [(1, day, True) for day in PATH] + [(1, d(-1), False)]
    g = stats.growth_series({1: d(-40)}, answers, D)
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


def test_growth_treats_a_day_with_two_prompts_as_one_review():
    # Two correct prompts on each of three days: one Box 1 step per day, not two.
    answers = [(1, day, True) for day in (d(-3), d(-3), d(-2), d(-2), d(-1), d(-1))]
    g = stats.growth_series({1: d(-3)}, answers, D)
    assert g.reached_weekly[-1] == 0          # would wrongly reach Box 3 if counted per prompt


def test_growth_day_with_one_missed_prompt_is_a_miss():
    answers = [(1, day, True) for day in PATH] + [(1, d(-1), True), (1, d(-1), False)]
    g = stats.growth_series({1: d(-40)}, answers, D)
    assert g.mastered[-1] == 0
