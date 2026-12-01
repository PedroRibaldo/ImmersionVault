from immersionvault.srs.session import QuizCard, QuizSession


def card(entry_id, mode="flashcard", prompt_index=0, prompts_for_card=1):
    return QuizCard(entry_id=entry_id, mode=mode, term=f"t{entry_id}", meaning_native="m",
                    grammar_notes="", sentence=None, sentence_translation=None,
                    sentence_audio={}, term_audio={},
                    prompt_index=prompt_index, prompts_for_card=prompts_for_card)


def pair(entry_id):
    return card(entry_id, prompt_index=0, prompts_for_card=2), card(entry_id, prompt_index=1, prompts_for_card=2)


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


def test_single_prompt_card_outcome_is_immediate():
    s = QuizSession([card(1), card(2)])
    assert s.answer(True).card_outcome is True
    assert s.answer(False).card_outcome is False


def test_two_prompt_card_succeeds_only_after_both_first_attempts():
    a0, a1 = pair(1)
    b0, b1 = pair(2)
    s = QuizSession([a0, b0, a1, b1])
    assert s.answer(True).card_outcome is None     # a0
    assert s.answer(True).card_outcome is None     # b0
    assert s.answer(True).card_outcome is True     # a1
    assert s.answer(True).card_outcome is True     # b1
    assert (s.total_cards, s.total_prompts, s.first_try_total) == (2, 4, 4)


def test_first_miss_decides_the_card_immediately_and_only_once():
    a0, a1 = pair(1)
    s = QuizSession([a0, a1])
    assert s.answer(False).card_outcome is False   # a0 missed -> requeued
    r = s.answer(True)                              # a1 first attempt
    assert r.first_attempt and r.card_outcome is None
    retry = s.answer(True)                          # a0 retry
    assert not retry.first_attempt and retry.card_outcome is None
    assert s.done


def test_each_prompt_has_its_own_first_attempt():
    a0, a1 = pair(1)
    s = QuizSession([a0, a1])
    assert s.answer(True).first_attempt
    assert s.answer(True).first_attempt
    assert (s.first_try_correct, s.first_try_total) == (2, 2)


def test_retry_queue_is_per_prompt():
    a0, a1 = pair(1)
    s = QuizSession([a0, a1])
    s.answer(False)
    s.answer(False)
    assert s.retries_waiting == 2
    assert [(c.entry_id, c.prompt_index) for c in s.queue_snapshot()] == [(1, 0), (1, 1)]


def test_skip_current_drops_a_prompt_without_grading():
    s = QuizSession([card(1), card(2)])
    s.skip_current()
    assert s.current.entry_id == 2 and s.cleared == 1 and s.first_try_total == 0


def test_practice_flag():
    assert QuizSession([card(1)], practice=True).practice
    assert not QuizSession([card(1)]).practice
