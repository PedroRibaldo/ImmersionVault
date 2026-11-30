from immersionvault.srs.session import QuizCard, QuizSession


def card(entry_id, mode="flashcard"):
    return QuizCard(entry_id=entry_id, mode=mode, term=f"t{entry_id}", meaning_native="m",
                    grammar_notes="", sentence=None, sentence_translation=None,
                    sentence_audio={}, term_audio={})


def test_empty_session_is_done():
    s = QuizSession([])
    assert s.done and s.current is None and s.total_cards == 0


def test_all_correct_first_try():
    s = QuizSession([card(1), card(2)])
    r1 = s.answer(True)
    assert (r1.entry_id, r1.correct, r1.first_attempt, r1.quiz_mode) == (1, True, True, "flashcard")
    s.answer(True)
    assert s.done
    assert (s.first_try_correct, s.first_try_total) == (2, 2)


def test_missed_card_is_requeued_at_end_and_retry_is_not_first_attempt():
    s = QuizSession([card(1), card(2), card(3)])
    assert s.answer(False).first_attempt is True      # 1 missed -> back of queue
    assert s.current.entry_id == 2
    s.answer(True)
    s.answer(True)
    assert s.current.entry_id == 1                     # retry of card 1
    retry = s.answer(True)
    assert retry.first_attempt is False and retry.correct
    assert s.done
    assert (s.first_try_correct, s.first_try_total) == (2, 3)


def test_card_repeats_until_correct():
    s = QuizSession([card(1)])
    s.answer(False)
    s.answer(False)
    assert not s.done and s.current.entry_id == 1
    s.answer(True)
    assert s.done
    assert s.first_try_total == 1


def test_progress_counters():
    s = QuizSession([card(1), card(2)])
    assert (s.cleared, s.total_cards, s.retries_waiting) == (0, 2, 0)
    s.answer(False)
    assert (s.cleared, s.retries_waiting) == (0, 1)
    s.answer(True)
    assert (s.cleared, s.retries_waiting) == (1, 1)
    s.answer(True)
    assert (s.cleared, s.retries_waiting) == (2, 0)


def test_answer_on_finished_session_raises():
    import pytest
    s = QuizSession([])
    with pytest.raises(RuntimeError):
        s.answer(True)
