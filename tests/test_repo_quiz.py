from datetime import date, timedelta

from immersionvault.db import repo, schema
from immersionvault.srs.scheduler import SrsState

TODAY = date(2026, 12, 1)


def make(conn, term, *, enrich=True):
    eid = repo.add_entry(conn, language="es", term=term)
    if enrich:
        repo.apply_enrichment(conn, eid, meaning_pt="m", grammar_notes="",
                              examples=[("Uno.", "Um."), ("Dos.", "Dois.")], auto_tags=[],
                              voice_region_if_unset=None, today=TODAY)
    return eid


def test_schema_v2_has_quiz_days(conn):
    assert schema.SCHEMA_VERSION == 2
    assert conn.execute("SELECT COUNT(*) FROM quiz_days").fetchone()[0] == 0


def test_v1_database_upgrades_to_v2(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    old = sqlite3.connect(db)
    old.executescript(f"BEGIN;{schema.MIGRATIONS[1]}PRAGMA user_version = 1;COMMIT;")
    old.execute("INSERT INTO entries (language, term, status, created_at, updated_at) "
                "VALUES ('es', 'hola', 'pending', 'x', 'x')")
    old.commit()
    old.close()
    c = schema.connect(db)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 2
    assert c.execute("SELECT term FROM entries").fetchone()[0] == "hola"
    c.close()


def test_due_entry_ids_only_enriched_and_due(conn):
    due_today = make(conn, "a")
    overdue = make(conn, "b")
    future = make(conn, "c")
    pending = make(conn, "d", enrich=False)
    repo.reset_srs(conn, pending, TODAY)  # pending entries are never quizzed
    repo.save_srs(conn, SrsState(overdue, 2, TODAY - timedelta(days=4)))
    repo.save_srs(conn, SrsState(future, 2, TODAY + timedelta(days=1)))
    assert repo.due_entry_ids(conn, TODAY) == [overdue, due_today]
    assert repo.count_due(conn, TODAY) == 2


def test_add_review(conn):
    eid = make(conn, "a")
    repo.add_review(conn, eid, "listen", correct=False, first_attempt=True,
                    reviewed_at="2026-12-01T09:00:00")
    repo.add_review(conn, eid, "listen", correct=True, first_attempt=False,
                    reviewed_at="2026-12-01T09:01:00")
    rows = conn.execute("SELECT quiz_mode, correct, first_attempt FROM reviews ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("listen", 0, 1), ("listen", 1, 0)]


def test_mark_quiz_day_completed_is_idempotent(conn):
    repo.mark_quiz_day_completed(conn, TODAY)
    repo.mark_quiz_day_completed(conn, TODAY)
    assert repo.quiz_day_completed(conn, TODAY)
    assert not repo.quiz_day_completed(conn, TODAY + timedelta(days=1))


def test_count_scheduled_only_enriched_cards(conn):
    assert repo.count_scheduled(conn) == 0
    make(conn, "a")
    pending = make(conn, "b", enrich=False)
    repo.reset_srs(conn, pending, TODAY)
    assert repo.count_scheduled(conn) == 1
