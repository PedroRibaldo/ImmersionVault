"""SQLite DDL and migrations. Queries live in repo.py, not here."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from immersionvault.text_utils import term_key, unaccent

_V1 = """
CREATE TABLE entries (
    id               INTEGER PRIMARY KEY,
    language         TEXT NOT NULL,
    term             TEXT NOT NULL,
    context_sentence TEXT,
    source           TEXT,
    meaning_pt       TEXT,
    grammar_notes    TEXT,
    voice_region     TEXT,
    status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'enriched', 'failed')),
    error_msg        TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE TABLE examples (
    id             INTEGER PRIMARY KEY,
    entry_id       INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    sentence       TEXT NOT NULL,
    translation_pt TEXT NOT NULL DEFAULT '',
    UNIQUE (entry_id, position)
);
CREATE TABLE audio (
    id        INTEGER PRIMARY KEY,
    entry_id  INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    kind      TEXT NOT NULL CHECK (kind IN ('term', 'context', 'example')),
    ref_id    INTEGER,
    speed     TEXT NOT NULL CHECK (speed IN ('normal', 'slow')),
    file_path TEXT NOT NULL
);
CREATE TABLE tags (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL CHECK (kind IN ('auto', 'manual'))
);
CREATE TABLE entry_tags (
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (entry_id, tag_id)
);
CREATE TABLE srs_state (
    entry_id      INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
    box           INTEGER NOT NULL DEFAULT 1 CHECK (box IN (1, 2, 3)),
    due_date      TEXT NOT NULL,
    weekly_streak INTEGER NOT NULL DEFAULT 0,
    last_reviewed TEXT
);
CREATE TABLE reviews (
    id            INTEGER PRIMARY KEY,
    entry_id      INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    reviewed_at   TEXT NOT NULL,
    quiz_mode     TEXT NOT NULL CHECK (quiz_mode IN ('listen', 'context', 'flashcard')),
    correct       INTEGER NOT NULL,
    first_attempt INTEGER NOT NULL
);
CREATE INDEX idx_entries_status ON entries(status);
CREATE INDEX idx_audio_entry ON audio(entry_id);
CREATE INDEX idx_srs_due ON srs_state(due_date);
CREATE INDEX idx_reviews_date ON reviews(reviewed_at);
"""

# v2: days on which the daily quiz was finished (or nothing was due) - feeds the streak.
_V2 = """
CREATE TABLE quiz_days (
    day          TEXT PRIMARY KEY,
    completed_at TEXT NOT NULL
);
"""

# v3: native language becomes data (Release 1); quiz streak days are per target language.
_V3 = """
ALTER TABLE entries  RENAME COLUMN meaning_pt     TO meaning_native;
ALTER TABLE examples RENAME COLUMN translation_pt TO translation_native;
ALTER TABLE entries  ADD COLUMN native_language TEXT NOT NULL DEFAULT 'pt-BR';
CREATE INDEX idx_entries_language ON entries(language);
CREATE TABLE quiz_days_new (
    day          TEXT NOT NULL,
    language     TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (day, language)
);
INSERT INTO quiz_days_new (day, language, completed_at)
    SELECT day, 'es', completed_at FROM quiz_days;
DROP TABLE quiz_days;
ALTER TABLE quiz_days_new RENAME TO quiz_days;
"""

# v4: the streak counts correct reviews in the current box (3 per box to move up), not only Box 3.
_V4 = """
ALTER TABLE srs_state RENAME COLUMN weekly_streak TO box_streak;
"""

MIGRATIONS: dict[int, str] = {1: _V1, 2: _V2, 3: _V3, 4: _V4}
SCHEMA_VERSION = max(MIGRATIONS)


def connect(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.create_function("unaccent", 1, unaccent, deterministic=True)
    conn.create_function("term_key", 1, term_key, deterministic=True)
    if str(path) != ":memory:":
        backup_before_migrate(conn, Path(path))
    migrate(conn)
    return conn


def backup_before_migrate(conn: sqlite3.Connection, path: Path) -> Path | None:
    """Copy an existing database aside before its schema is upgraded. Never overwrites."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current == 0 or current >= SCHEMA_VERSION:
        return None
    target = path.with_name(f"{path.stem}.v{current}.bak{path.suffix}")
    n = 1
    while target.exists():
        target = path.with_name(f"{path.stem}.v{current}.bak.{n}{path.suffix}")
        n += 1
    dest = sqlite3.connect(str(target))
    try:
        conn.backup(dest)
    finally:
        dest.close()
    return target


def migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version in sorted(MIGRATIONS):
        if version > current:
            conn.executescript(
                f"BEGIN;\n{MIGRATIONS[version]}\nPRAGMA user_version = {version};\nCOMMIT;"
            )
