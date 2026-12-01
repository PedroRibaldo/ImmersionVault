from datetime import date, timedelta

from immersionvault.srs.scheduler import (
    MASTERED_STREAK, PROMOTE_AFTER, SrsState, apply_answer, is_due, is_mastered, new_state,
)

TODAY = date(2026, 12, 1)


def days(n):
    return TODAY + timedelta(days=n)


def test_new_state_is_box1_due_today():
    s = new_state(7, TODAY)
    assert (s.entry_id, s.box, s.due_date, s.box_streak) == (7, 1, TODAY, 0)
    assert is_due(s, TODAY)


def test_correct_in_box1_stays_until_third_correct():
    s = apply_answer(new_state(1, TODAY), True, TODAY)
    assert (s.box, s.box_streak, s.due_date, s.last_reviewed) == (1, 1, days(1), TODAY)
    s = apply_answer(s, True, days(1))
    assert (s.box, s.box_streak, s.due_date) == (1, 2, days(2))
    s = apply_answer(s, True, days(2))
    assert (s.box, s.box_streak, s.due_date) == (2, 0, days(5))


def test_box2_needs_three_correct_to_reach_box3():
    s = SrsState(1, 2, TODAY)
    s = apply_answer(s, True, TODAY)
    assert (s.box, s.box_streak, s.due_date) == (2, 1, days(3))
    s = apply_answer(s, True, days(3))
    assert (s.box, s.box_streak, s.due_date) == (2, 2, days(6))
    s = apply_answer(s, True, days(6))
    assert (s.box, s.box_streak, s.due_date) == (3, 0, days(13))


def test_correct_box3_stays_and_counts():
    s = apply_answer(SrsState(1, 3, TODAY, box_streak=4), True, TODAY)
    assert (s.box, s.box_streak, s.due_date) == (3, 5, days(7))


def test_miss_from_any_box_and_step_resets_to_box1_due_tomorrow():
    for box in (1, 2, 3):
        for streak in range(PROMOTE_AFTER):
            s = apply_answer(SrsState(1, box, TODAY, box_streak=streak), False, TODAY)
            assert (s.box, s.box_streak, s.due_date) == (1, 0, days(1))


def test_fastest_path_reaches_box3_on_day_18():
    s = new_state(1, TODAY)
    reviewed = []
    while s.box < 3:
        reviewed.append((s.due_date - TODAY).days)
        s = apply_answer(s, True, s.due_date)
    assert reviewed == [0, 1, 2, 5, 8, 11]
    assert s.due_date == days(18)


def test_overdue_review_counts_once_from_the_day_answered():
    s = apply_answer(SrsState(1, 2, TODAY - timedelta(days=10), box_streak=1), True, TODAY)
    assert (s.box, s.box_streak, s.due_date) == (2, 2, days(3))


def test_mastered_after_three_correct_in_box3():
    s = SrsState(1, 3, TODAY)
    for i in range(MASTERED_STREAK):
        assert not is_mastered(s)
        s = apply_answer(s, True, days(7 * i))
    assert is_mastered(s)


def test_mastered_card_still_resurfaces_weekly_and_resets_on_miss():
    s = SrsState(1, 3, TODAY, box_streak=10)
    assert apply_answer(s, True, TODAY).due_date == days(7)
    assert not is_mastered(apply_answer(s, False, TODAY))


def test_interval_never_exceeds_seven_days():
    s = new_state(1, TODAY)
    for _ in range(30):
        nxt = apply_answer(s, True, s.due_date)
        assert (nxt.due_date - s.due_date).days <= 7
        s = nxt


def test_overdue_card_is_due():
    assert is_due(SrsState(1, 2, TODAY - timedelta(days=10)), TODAY)
    assert not is_due(SrsState(1, 2, days(1)), TODAY)
