from datetime import date, timedelta

from immersionvault import dashboard_service
from immersionvault.db import repo
from immersionvault.srs.scheduler import SrsState

TODAY = date.today()


def make(conn, term, enrich=True):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term=term)
    if enrich:
        repo.apply_enrichment(conn, eid, meaning_native="m", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                              auto_tags=[], voice_region_if_unset=None, today=TODAY)
    return eid


def test_empty_database(conn):
    data = dashboard_service.load(conn, TODAY, language="es")
    assert data.total_words == 0 and data.due_today == 0 and data.mastered == 0
    assert data.accuracy_30d is None and (data.current_streak, data.longest_streak) == (0, 0)
    assert data.growth.days == []


def test_dashboard_numbers(conn):
    a, b, c = make(conn, "a"), make(conn, "b"), make(conn, "c")
    make(conn, "pending", enrich=False)
    repo.save_srs(conn, SrsState(b, 3, TODAY + timedelta(days=7), weekly_streak=3))
    repo.save_srs(conn, SrsState(c, 2, TODAY + timedelta(days=3)))
    repo.add_review(conn, a, "flashcard", correct=True, first_attempt=True)
    repo.add_review(conn, a, "flashcard", correct=False, first_attempt=True)
    repo.add_review(conn, a, "flashcard", correct=True, first_attempt=False)  # retry: ignored
    repo.mark_quiz_day_completed(conn, TODAY, language="es")
    repo.mark_quiz_day_completed(conn, TODAY - timedelta(days=1), language="es")
    data = dashboard_service.load(conn, TODAY, language="es")
    assert data.words_by_language == {"es": 4} and data.total_words == 4
    assert data.due_today == 1 and data.mastered == 1
    assert data.accuracy_30d == 50 and data.accuracy_counts == (1, 2)
    assert (data.current_streak, data.longest_streak, data.completed_today) == (2, 2, True)
    assert data.distribution == {"Daily": 1, "Every 3 days": 1, "Weekly": 0, "Mastered": 1}
    assert data.growth.captured[-1] == 4


def test_old_reviews_outside_30_day_window_are_ignored(conn):
    a = make(conn, "a")
    conn.execute("INSERT INTO reviews (entry_id, reviewed_at, quiz_mode, correct, first_attempt) "
                 "VALUES (?, ?, 'flashcard', 0, 1)", (a, (TODAY - timedelta(days=40)).isoformat()))
    conn.commit()
    assert dashboard_service.load(conn, TODAY, language="es").accuracy_30d is None


def test_dashboard_filters_by_language_but_lists_all(conn):
    make(conn, "a")
    it = repo.add_entry(conn, language="it", native_language="pt-BR", term="ciao")
    repo.apply_enrichment(conn, it, meaning_native="oi", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                          auto_tags=[], voice_region_if_unset=None, today=TODAY)
    repo.add_review(conn, it, "flashcard", correct=True, first_attempt=True)
    data = dashboard_service.load(conn, TODAY, language="es")
    assert data.words_by_language == {"es": 1, "it": 1}
    assert data.total_words == 1 and data.due_today == 1
    assert data.accuracy_counts == (0, 0)
    assert data.growth.captured[-1] == 1
    it_data = dashboard_service.load(conn, TODAY, language="it")
    assert it_data.accuracy_counts == (1, 1)
