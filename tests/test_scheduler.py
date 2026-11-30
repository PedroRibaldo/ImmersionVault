from datetime import date, timedelta

from immersionvault.srs.scheduler import (
    MASTERED_STREAK, SrsState, apply_answer, is_due, is_mastered, new_state,
)

TODAY = date(2026, 12, 1)


def test_new_state_is_box1_due_today():
    s = new_state(7, TODAY)
    assert (s.entry_id, s.box, s.due_date, s.weekly_streak) == (7, 1, TODAY, 0)
    assert is_due(s, TODAY)


def test_correct_box1_goes_to_box2_in_3_days():
    s = apply_answer(new_state(1, TODAY), True, TODAY)
    assert s.box == 2
    assert s.due_date == TODAY + timedelta(days=3)
    assert s.last_reviewed == TODAY


def test_correct_box2_goes_to_box3_in_7_days():
    s = apply_answer(SrsState(1, 2, TODAY), True, TODAY)
    assert s.box == 3
    assert s.due_date == TODAY + timedelta(days=7)
    assert s.weekly_streak == 0


def test_correct_box3_stays_and_increments_streak():
    s = apply_answer(SrsState(1, 3, TODAY, weekly_streak=1), True, TODAY)
    assert s.box == 3
    assert s.weekly_streak == 2
    assert s.due_date == TODAY + timedelta(days=7)


def test_miss_from_any_box_resets_to_box1_due_tomorrow():
    for box in (1, 2, 3):
        s = apply_answer(SrsState(1, box, TODAY, weekly_streak=5), False, TODAY)
        assert s.box == 1
        assert s.weekly_streak == 0
        assert s.due_date == TODAY + timedelta(days=1)


def test_mastered_after_three_correct_in_box3():
    s = SrsState(1, 3, TODAY)
    for i in range(MASTERED_STREAK):
        assert not is_mastered(s)
        s = apply_answer(s, True, TODAY + timedelta(days=7 * i))
    assert is_mastered(s)


def test_mastered_card_still_resurfaces_weekly_and_resets_on_miss():
    s = SrsState(1, 3, TODAY, weekly_streak=10)
    assert apply_answer(s, True, TODAY).due_date == TODAY + timedelta(days=7)
    missed = apply_answer(s, False, TODAY)
    assert not is_mastered(missed)


def test_interval_never_exceeds_seven_days():
    s = new_state(1, TODAY)
    for _ in range(20):
        nxt = apply_answer(s, True, s.due_date)
        assert (nxt.due_date - s.due_date).days <= 7
        s = nxt


def test_overdue_card_is_due():
    s = SrsState(1, 2, TODAY - timedelta(days=10))
    assert is_due(s, TODAY)
    assert not is_due(SrsState(1, 2, TODAY + timedelta(days=1)), TODAY)
