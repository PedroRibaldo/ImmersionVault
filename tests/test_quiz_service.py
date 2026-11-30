import random
from datetime import date, timedelta

from immersionvault import quiz_service
from immersionvault.db import repo
from immersionvault.srs.session import AnswerResult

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


def test_available_modes():
    assert quiz_service.available_modes(has_sentence=False, has_sentence_audio=False) == ["flashcard"]
    assert quiz_service.available_modes(has_sentence=True, has_sentence_audio=False) == ["flashcard", "context"]
    assert quiz_service.available_modes(has_sentence=True, has_sentence_audio=True) == [
        "flashcard", "context", "listen"]


def test_card_uses_context_sentence_and_its_audio(conn, tmp_path):
    eid = make(conn, "chévere", sentence="¡Qué chévere!")
    add_audio(conn, tmp_path, eid, "context")
    add_audio(conn, tmp_path, eid, "term")
    [card] = quiz_service.build_session(conn, tmp_path, TODAY, language="es", rng=random.Random(1)).queue_snapshot()
    assert card.sentence == "¡Qué chévere!" and card.sentence_translation is None
    assert set(card.sentence_audio) == {"normal", "slow"} and set(card.term_audio) == {"normal", "slow"}
    assert card.meaning_native == "m-chévere" and card.grammar_notes == "g"


def test_card_falls_back_to_first_example_with_translation(conn, tmp_path):
    eid = make(conn, "vale")
    ex1 = repo.get_entry(conn, eid).examples[0]
    add_audio(conn, tmp_path, eid, "example", ex1.id)
    [card] = quiz_service.build_session(conn, tmp_path, TODAY, language="es", rng=random.Random(1)).queue_snapshot()
    assert (card.sentence, card.sentence_translation) == ("Uno.", "Um.")
    assert set(card.sentence_audio) == {"normal", "slow"}


def test_listen_mode_never_chosen_without_audio_files(conn, tmp_path):
    for i in range(30):
        make(conn, f"w{i}", sentence="Hola.")
    session = quiz_service.build_session(conn, tmp_path, TODAY, language="es", rng=random.Random(7))
    modes = {c.mode for c in session.queue_snapshot()}
    assert "listen" not in modes and modes == {"flashcard", "context"}


def test_missing_audio_file_on_disk_is_ignored(conn, tmp_path):
    eid = make(conn, "x", sentence="Hola.")
    repo.add_audio(conn, eid, "context", None, "normal", "gone.mp3")
    [card] = quiz_service.build_session(conn, tmp_path, TODAY, language="es", rng=random.Random(1)).queue_snapshot()
    assert card.sentence_audio == {}


def test_only_due_cards_are_included(conn, tmp_path):
    due = make(conn, "due")
    later = make(conn, "later")
    repo.reset_srs(conn, later, TODAY + timedelta(days=2))
    session = quiz_service.build_session(conn, tmp_path, TODAY, language="es", rng=random.Random(1))
    assert [c.entry_id for c in session.queue_snapshot()] == [due]


def test_record_first_attempt_updates_schedule_and_logs(conn):
    eid = make(conn, "x")
    quiz_service.record_answer(conn, AnswerResult(eid, "context", True, True), TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.due_date) == (2, TODAY + timedelta(days=3))
    row = conn.execute("SELECT quiz_mode, correct, first_attempt FROM reviews").fetchone()
    assert tuple(row) == ("context", 1, 1)


def test_record_miss_then_retry(conn):
    eid = make(conn, "x")
    repo.save_srs(conn, repo.get_srs(conn, eid).__class__(eid, 3, TODAY, weekly_streak=2))
    quiz_service.record_answer(conn, AnswerResult(eid, "listen", False, True), TODAY)
    quiz_service.record_answer(conn, AnswerResult(eid, "listen", True, False), TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.due_date, s.weekly_streak) == (1, TODAY + timedelta(days=1), 0)
    assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 2


def test_record_answer_for_deleted_entry_is_ignored(conn):
    eid = make(conn, "x")
    repo.delete_entry(conn, eid)
    quiz_service.record_answer(conn, AnswerResult(eid, "flashcard", True, True), TODAY)
    assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0
