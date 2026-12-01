import random
from datetime import date, timedelta

from immersionvault import quiz_service
from immersionvault.db import repo
from immersionvault.srs.scheduler import SrsState
from immersionvault.srs.session import AnswerResult, QuizCard

TODAY = date(2026, 12, 1)


def make(conn, term, *, sentence=None, examples=(("Uno.", "Um."), ("Dos.", "Dois."))):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term=term, context_sentence=sentence)
    repo.apply_enrichment(conn, eid, meaning_native=f"m-{term}", grammar_notes="g",
                          examples=list(examples), auto_tags=[], voice_region_if_unset=None, today=TODAY)
    return eid


def add_audio(conn, audio_dir, eid, kind, ref_id=None):
    audio_dir.mkdir(exist_ok=True)
    for speed in ("normal", "slow"):
        name = f"{eid}-{kind}-{ref_id}-{speed}.mp3"
        (audio_dir / name).write_bytes(b"x")
        repo.add_audio(conn, eid, kind, ref_id, speed, name)


def session_for(conn, audio_dir, seed=1):
    return quiz_service.build_session(conn, audio_dir, TODAY, language="es", rng=random.Random(seed))


def test_available_modes():
    assert quiz_service.available_modes(has_sentence=False, has_sentence_audio=False) == ["flashcard"]
    assert quiz_service.available_modes(has_sentence=True, has_sentence_audio=False) == ["flashcard", "context"]
    assert quiz_service.available_modes(has_sentence=True, has_sentence_audio=True) == [
        "flashcard", "context", "listen"]


def test_sentence_pool_is_context_then_examples_with_their_audio(conn, tmp_path):
    eid = make(conn, "chévere", sentence="¡Qué chévere!")
    add_audio(conn, tmp_path, eid, "context")
    ex1 = repo.get_entry(conn, eid).examples[0]
    add_audio(conn, tmp_path, eid, "example", ex1.id)
    entry = repo.get_entry(conn, eid)
    pool = quiz_service.sentence_pool(entry, quiz_service._audio_files(conn, eid, tmp_path))
    assert [(o.text, o.translation) for o in pool] == [
        ("¡Qué chévere!", None), ("Uno.", "Um."), ("Dos.", "Dois.")]
    assert [set(o.audio) for o in pool] == [{"normal", "slow"}, {"normal", "slow"}, set()]


def test_prompt_carries_card_content_and_term_audio(conn, tmp_path):
    eid = make(conn, "chévere", sentence="¡Qué chévere!")
    add_audio(conn, tmp_path, eid, "term")
    for p in session_for(conn, tmp_path).queue_snapshot():
        assert p.meaning_native == "m-chévere" and p.grammar_notes == "g"
        assert set(p.term_audio) == {"normal", "slow"}
        assert p.sentence in ("¡Qué chévere!", "Uno.", "Dos.")


def test_box1_and_box2_cards_get_two_prompts_box3_one(conn, tmp_path):
    a, b, c = make(conn, "a"), make(conn, "b"), make(conn, "c")
    repo.save_srs(conn, SrsState(b, 2, TODAY))
    repo.save_srs(conn, SrsState(c, 3, TODAY))
    prompts = session_for(conn, tmp_path).queue_snapshot()
    counts = {eid: sum(p.entry_id == eid for p in prompts) for eid in (a, b, c)}
    assert counts == {a: 2, b: 2, c: 1}
    assert {(p.entry_id, p.prompt_index, p.prompts_for_card) for p in prompts if p.entry_id == a} == {
        (a, 0, 2), (a, 1, 2)}


def test_two_prompts_use_different_modes_and_sentences(conn, tmp_path):
    eid = make(conn, "x", sentence="Ctx x.")
    add_audio(conn, tmp_path, eid, "context")
    for ex in repo.get_entry(conn, eid).examples:
        add_audio(conn, tmp_path, eid, "example", ex.id)
    for seed in range(30):
        p0, p1 = sorted(session_for(conn, tmp_path, seed).queue_snapshot(), key=lambda p: p.prompt_index)
        assert p0.mode != p1.mode
        assert p0.sentence != p1.sentence


def test_card_without_any_sentence_gets_two_flashcards(conn, tmp_path):
    make(conn, "solo", examples=())
    prompts = session_for(conn, tmp_path).queue_snapshot()
    assert [p.mode for p in prompts] == ["flashcard", "flashcard"]
    assert all(p.sentence is None for p in prompts)


def test_listen_uses_only_sentences_with_audio(conn, tmp_path):
    eid = make(conn, "x", sentence="Ctx x.")
    ex2 = repo.get_entry(conn, eid).examples[1]
    add_audio(conn, tmp_path, eid, "example", ex2.id)
    for seed in range(30):
        for p in session_for(conn, tmp_path, seed).queue_snapshot():
            if p.mode == "listen":
                assert p.sentence == "Dos." and set(p.sentence_audio) == {"normal", "slow"}


def test_listen_mode_never_chosen_without_audio_files(conn, tmp_path):
    for i in range(30):
        make(conn, f"w{i}", sentence="Hola.")
    modes = {c.mode for c in session_for(conn, tmp_path, 7).queue_snapshot()}
    assert "listen" not in modes and modes == {"flashcard", "context"}


def test_missing_audio_file_on_disk_is_ignored(conn, tmp_path):
    eid = make(conn, "x", sentence="Hola.", examples=())
    repo.add_audio(conn, eid, "context", None, "normal", "gone.mp3")
    assert all(p.sentence_audio == {} for p in session_for(conn, tmp_path).queue_snapshot())


def test_only_due_cards_are_included(conn, tmp_path):
    due = make(conn, "due")
    later = make(conn, "later")
    repo.reset_srs(conn, later, TODAY + timedelta(days=2))
    session = session_for(conn, tmp_path)
    assert {c.entry_id for c in session.queue_snapshot()} == {due}


def test_prompts_of_a_card_are_never_adjacent_with_several_cards(conn, tmp_path):
    for i in range(5):
        make(conn, f"w{i}")
    for seed in range(40):
        ids = [p.entry_id for p in session_for(conn, tmp_path, seed).queue_snapshot()]
        assert all(x != y for x, y in zip(ids, ids[1:]))


def _q(entry_id, idx):
    return QuizCard(entry_id=entry_id, mode="flashcard", term="t", meaning_native="m", grammar_notes="",
                    sentence=None, sentence_translation=None, prompt_index=idx, prompts_for_card=2)


class _AdversarialShuffle(random.Random):
    """Firsts ascending, seconds descending by id: forces a collision at the boundary."""
    def shuffle(self, x):
        x.sort(key=lambda c: c.entry_id if c.prompt_index == 0 else -c.entry_id)


def test_order_rotates_seconds_when_boundary_collides():
    groups = [[_q(1, 0), _q(1, 1)], [_q(2, 0), _q(2, 1)]]
    ordered = quiz_service.order_prompts(groups, _AdversarialShuffle())
    assert [(p.entry_id, p.prompt_index) for p in ordered] == [(1, 0), (2, 0), (1, 1), (2, 1)]


def test_record_answer_without_outcome_only_logs(conn):
    eid = make(conn, "x")
    quiz_service.record_answer(conn, AnswerResult(eid, "context", True, True, None), TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.box_streak, s.due_date) == (1, 0, TODAY)
    assert tuple(conn.execute("SELECT quiz_mode, correct, first_attempt FROM reviews").fetchone()) == (
        "context", 1, 1)


def test_record_answer_with_outcome_applies_schedule(conn):
    eid = make(conn, "x")
    quiz_service.record_answer(conn, AnswerResult(eid, "listen", True, True, True), TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.box_streak, s.due_date) == (1, 1, TODAY + timedelta(days=1))


def test_record_miss_outcome_resets_box3_card(conn):
    eid = make(conn, "x")
    repo.save_srs(conn, SrsState(eid, 3, TODAY, box_streak=2))
    quiz_service.record_answer(conn, AnswerResult(eid, "listen", False, True, False), TODAY)
    quiz_service.record_answer(conn, AnswerResult(eid, "listen", True, False, None), TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.due_date, s.box_streak) == (1, TODAY + timedelta(days=1), 0)
    assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 2


def test_record_answer_for_deleted_entry_is_ignored(conn):
    eid = make(conn, "x")
    repo.delete_entry(conn, eid)
    quiz_service.record_answer(conn, AnswerResult(eid, "flashcard", True, True, True), TODAY)
    assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0


def test_practice_prefers_weak_cards_and_caps_at_size(conn):
    weak = [make(conn, f"w{i}") for i in range(25)]                 # all Box 1
    ids = quiz_service.practice_entry_ids(conn, TODAY, language="es", rng=random.Random(3))
    assert len(ids) == 20 and len(set(ids)) == 20 and set(ids) <= set(weak)


def test_practice_tops_up_with_other_cards(conn):
    weak = [make(conn, f"w{i}") for i in range(3)]
    strong = [make(conn, f"s{i}") for i in range(30)]
    for eid in strong:
        repo.save_srs(conn, SrsState(eid, 3, TODAY + timedelta(days=7)))
    ids = quiz_service.practice_entry_ids(conn, TODAY, language="es", rng=random.Random(3))
    assert len(ids) == 20 and len(set(ids)) == 20
    assert set(ids[:3]) == set(weak) and set(ids[3:]) <= set(strong)   # weak cards come first


def test_practice_session_has_one_prompt_per_card_and_is_flagged(conn, tmp_path):
    for i in range(4):
        make(conn, f"w{i}")
    s = quiz_service.build_practice_session(conn, tmp_path, TODAY, language="es", rng=random.Random(1))
    assert s.practice and s.total_prompts == 4 and s.total_cards == 4
    assert all(p.prompts_for_card == 1 for p in s.queue_snapshot())
