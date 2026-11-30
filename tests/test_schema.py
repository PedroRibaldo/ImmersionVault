from immersionvault.db import schema

EXPECTED_TABLES = {"entries", "examples", "audio", "tags", "entry_tags", "srs_state", "reviews"}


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
