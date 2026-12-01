from immersionvault.db import schema

EXPECTED_TABLES = {"entries", "examples", "audio", "tags", "entry_tags", "srs_state", "reviews", "quiz_days"}


def table_names(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {r["name"] for r in rows}


def test_all_tables_created(conn):
    assert EXPECTED_TABLES <= table_names(conn)


def test_user_version_set(conn):
    assert conn.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_migrate_is_idempotent(conn):
    schema.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_foreign_keys_cascade(conn):
    conn.execute(
        "INSERT INTO entries (id, language, term, status, created_at, updated_at) "
        "VALUES (1, 'es', 'hola', 'pending', 'x', 'x')"
    )
    conn.execute("INSERT INTO examples (entry_id, position, sentence) VALUES (1, 1, 'Hola.')")
    conn.execute("DELETE FROM entries WHERE id = 1")
    assert conn.execute("SELECT COUNT(*) FROM examples").fetchone()[0] == 0


def test_unaccent_sql_function(conn):
    assert conn.execute("SELECT unaccent('Canción')").fetchone()[0] == "cancion"


def test_file_database_persists(tmp_path):
    db = tmp_path / "vocab.db"
    c = schema.connect(db)
    c.execute(
        "INSERT INTO entries (language, term, status, created_at, updated_at) "
        "VALUES ('es', 'hola', 'pending', 'x', 'x')"
    )
    c.commit()
    c.close()
    c2 = schema.connect(db)
    assert c2.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 1
    c2.close()


import sqlite3  # noqa: E402


def columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def make_v2_db(path):
    old = sqlite3.connect(path)
    old.executescript(
        f"BEGIN;{schema.MIGRATIONS[1]}{schema.MIGRATIONS[2]}PRAGMA user_version = 2;COMMIT;")
    old.execute("INSERT INTO entries (id, language, term, meaning_pt, status, created_at, updated_at) "
                "VALUES (1, 'es', 'hola', 'olá', 'enriched', 'x', 'x')")
    old.execute("INSERT INTO examples (entry_id, position, sentence, translation_pt) "
                "VALUES (1, 1, 'Hola.', 'Olá.')")
    old.execute("INSERT INTO quiz_days (day, completed_at) VALUES ('2026-11-29', 'x')")
    old.commit()
    old.close()


def test_fresh_database_has_current_columns(conn):
    assert schema.SCHEMA_VERSION == 4
    assert "box_streak" in columns(conn, "srs_state")
    assert "weekly_streak" not in columns(conn, "srs_state")
    assert {"meaning_native", "native_language"} <= columns(conn, "entries")
    assert "meaning_pt" not in columns(conn, "entries")
    assert "translation_native" in columns(conn, "examples")
    assert columns(conn, "quiz_days") == {"day", "language", "completed_at"}


def test_v2_database_upgrades_to_v3_keeping_data(tmp_path):
    db = tmp_path / "vocab.db"
    make_v2_db(db)
    c = schema.connect(db)
    assert c.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
    row = c.execute("SELECT meaning_native, native_language FROM entries").fetchone()
    assert (row[0], row[1]) == ("olá", "pt-BR")
    assert c.execute("SELECT translation_native FROM examples").fetchone()[0] == "Olá."
    assert tuple(c.execute("SELECT day, language FROM quiz_days").fetchone()) == ("2026-11-29", "es")
    c.close()


def test_upgrade_writes_backup_with_old_schema(tmp_path):
    db = tmp_path / "vocab.db"
    make_v2_db(db)
    schema.connect(db).close()
    backup = tmp_path / "vocab.v2.bak.db"
    assert backup.exists()
    old = sqlite3.connect(backup)
    assert old.execute("PRAGMA user_version").fetchone()[0] == 2
    assert old.execute("SELECT meaning_pt FROM entries").fetchone()[0] == "olá"
    old.close()


def test_no_backup_for_fresh_or_current_database(tmp_path):
    db = tmp_path / "vocab.db"
    schema.connect(db).close()
    schema.connect(db).close()
    assert sorted(p.name for p in tmp_path.glob("*.bak*")) == []


def test_existing_backup_is_never_overwritten(tmp_path):
    db = tmp_path / "vocab.db"
    make_v2_db(db)
    (tmp_path / "vocab.v2.bak.db").write_bytes(b"keep me")
    schema.connect(db).close()
    assert (tmp_path / "vocab.v2.bak.db").read_bytes() == b"keep me"
    assert (tmp_path / "vocab.v2.bak.1.db").exists()


def test_v3_database_upgrades_to_v4_keeping_streaks(tmp_path):
    db = tmp_path / "vocab.db"
    old = sqlite3.connect(db)
    old.executescript("BEGIN;" + schema.MIGRATIONS[1] + schema.MIGRATIONS[2] + schema.MIGRATIONS[3]
                      + "PRAGMA user_version = 3;COMMIT;")
    old.execute("INSERT INTO entries (id, language, term, status, created_at, updated_at) "
                "VALUES (1, 'es', 'hola', 'enriched', 'x', 'x'), (2, 'es', 'adiós', 'enriched', 'x', 'x')")
    old.execute("INSERT INTO srs_state (entry_id, box, due_date, weekly_streak) "
                "VALUES (1, 3, '2026-12-01', 2), (2, 2, '2026-12-03', 0)")
    old.commit()
    old.close()
    c = schema.connect(db)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 4
    rows = [tuple(r) for r in c.execute("SELECT entry_id, box, box_streak FROM srs_state ORDER BY entry_id")]
    assert rows == [(1, 3, 2), (2, 2, 0)]
    c.close()
