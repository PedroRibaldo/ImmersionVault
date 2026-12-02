"""All SQL for ImmersionVault. Other modules call these functions only."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterable, Sequence

from immersionvault.srs.scheduler import MASTERED_STREAK, SrsState, new_state
from immersionvault.text_utils import like_pattern, term_key

EDITABLE_FIELDS = frozenset(
    {"term", "context_sentence", "source", "meaning_native", "grammar_notes", "voice_region"}
)


@dataclass(frozen=True)
class Example:
    id: int
    position: int
    sentence: str
    translation_native: str


@dataclass(frozen=True)
class Tag:
    name: str
    kind: str


@dataclass
class Entry:
    id: int
    language: str
    term: str
    context_sentence: str | None
    source: str | None
    meaning_native: str | None
    grammar_notes: str | None
    voice_region: str | None
    status: str
    error_msg: str | None
    created_at: str
    updated_at: str
    native_language: str
    examples: list[Example] = field(default_factory=list)
    tags: list[Tag] = field(default_factory=list)


@dataclass(frozen=True)
class AudioRow:
    id: int
    kind: str
    ref_id: int | None
    speed: str
    file_path: str


@dataclass(frozen=True)
class LibraryRow:
    id: int
    term: str
    meaning_native: str | None
    status: str
    created_at: str
    box: int | None
    mastered: bool


@dataclass(frozen=True)
class TermMatch:
    id: int
    created_at: str


@dataclass(frozen=True)
class ExportRow:
    entry: Entry
    audio: list[AudioRow]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _attach_tags(conn: sqlite3.Connection, entry_id: int, names: Iterable[str], kind: str) -> None:
    for name in names:
        name = name.strip()
        if not name:
            continue
        conn.execute(
            "INSERT INTO tags (name, kind) VALUES (?, ?) ON CONFLICT(name) DO NOTHING", (name, kind)
        )
        tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()[0]
        conn.execute(
            "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id) VALUES (?, ?)", (entry_id, tag_id)
        )


def _detach_tags(conn: sqlite3.Connection, entry_id: int, kind: str) -> None:
    conn.execute(
        "DELETE FROM entry_tags WHERE entry_id = ? "
        "AND tag_id IN (SELECT id FROM tags WHERE kind = ?)",
        (entry_id, kind),
    )


# ---------- entries ----------

def add_entry(
    conn: sqlite3.Connection, *, language: str, native_language: str, term: str,
    context_sentence: str | None = None, source: str | None = None,
    voice_region: str | None = None, manual_tags: Iterable[str] = (),
) -> int:
    term = term.strip()
    if not term:
        raise ValueError("term is required")
    now = _now()
    with conn:
        cur = conn.execute(
            "INSERT INTO entries (language, native_language, term, context_sentence, source, "
            "voice_region, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (language, native_language, term, _blank_to_none(context_sentence),
             _blank_to_none(source), voice_region, now, now),
        )
        entry_id = cur.lastrowid
        _attach_tags(conn, entry_id, manual_tags, "manual")
    return entry_id


def find_same_term(conn: sqlite3.Connection, language: str, term: str) -> list[TermMatch]:
    """Entries in `language` whose term matches ignoring case, accents and extra spaces. Newest first."""
    key = term_key(term)
    if not key:
        return []
    rows = conn.execute(
        "SELECT id, created_at FROM entries WHERE language = ? AND term_key(term) = ? "
        "ORDER BY created_at DESC, id DESC",
        (language, key),
    ).fetchall()
    return [TermMatch(r["id"], r["created_at"]) for r in rows]


def get_entry(conn: sqlite3.Connection, entry_id: int) -> Entry | None:
    row = conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
    if row is None:
        return None
    examples = [
        Example(r["id"], r["position"], r["sentence"], r["translation_native"])
        for r in conn.execute(
            "SELECT * FROM examples WHERE entry_id = ? ORDER BY position", (entry_id,)
        )
    ]
    tags = [
        Tag(r["name"], r["kind"])
        for r in conn.execute(
            "SELECT t.name, t.kind FROM tags t JOIN entry_tags et ON et.tag_id = t.id "
            "WHERE et.entry_id = ? ORDER BY t.kind, t.name COLLATE NOCASE",
            (entry_id,),
        )
    ]
    return Entry(**{k: row[k] for k in row.keys()}, examples=examples, tags=tags)


def apply_enrichment(
    conn: sqlite3.Connection, entry_id: int, *, meaning_native: str, grammar_notes: str,
    examples: Sequence[tuple[str, str]], auto_tags: Iterable[str],
    voice_region_if_unset: str | None, today: date,
) -> None:
    with conn:
        current = conn.execute("SELECT voice_region FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if current is not None and current[0] is None and voice_region_if_unset:
            # Audio made earlier with the default voice no longer matches the card's accent.
            # Regenerating is cheap: files are cached by text + voice + speed.
            conn.execute("DELETE FROM audio WHERE entry_id = ?", (entry_id,))
        conn.execute(
            "UPDATE entries SET meaning_native = ?, grammar_notes = ?, "
            "voice_region = COALESCE(voice_region, ?), status = 'enriched', error_msg = NULL, "
            "updated_at = ? WHERE id = ?",
            (meaning_native, grammar_notes, voice_region_if_unset, _now(), entry_id),
        )
        conn.execute("DELETE FROM examples WHERE entry_id = ?", (entry_id,))
        conn.execute("DELETE FROM audio WHERE entry_id = ? AND kind = 'example'", (entry_id,))
        for position, (sentence, translation) in enumerate(examples, start=1):
            conn.execute(
                "INSERT INTO examples (entry_id, position, sentence, translation_native) "
                "VALUES (?, ?, ?, ?)",
                (entry_id, position, sentence, translation),
            )
        _detach_tags(conn, entry_id, "auto")
        _attach_tags(conn, entry_id, auto_tags, "auto")
        conn.execute(
            "INSERT OR IGNORE INTO srs_state (entry_id, box, due_date, box_streak) "
            "VALUES (?, 1, ?, 0)",
            (entry_id, today.isoformat()),
        )


def mark_failed(conn: sqlite3.Connection, entry_id: int, message: str) -> None:
    with conn:
        conn.execute(
            "UPDATE entries SET status = 'failed', error_msg = ?, updated_at = ? WHERE id = ?",
            (message, _now(), entry_id),
        )


def note_pending_reason(conn: sqlite3.Connection, entry_id: int, message: str) -> None:
    """Explain why a pending entry is still waiting (shown in the card), without failing it."""
    with conn:
        conn.execute(
            "UPDATE entries SET error_msg = ? WHERE id = ? AND status = 'pending'",
            (message, entry_id),
        )


def set_pending(conn: sqlite3.Connection, entry_id: int) -> None:
    with conn:
        conn.execute(
            "UPDATE entries SET status = 'pending', error_msg = NULL, updated_at = ? WHERE id = ?",
            (_now(), entry_id),
        )


def set_native_language(conn: sqlite3.Connection, entry_id: int, native_language: str) -> None:
    with conn:
        conn.execute(
            "UPDATE entries SET native_language = ?, updated_at = ? WHERE id = ?",
            (native_language, _now(), entry_id),
        )


def update_entry_fields(conn: sqlite3.Connection, entry_id: int, **fields: str | None) -> None:
    unknown = set(fields) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"not editable: {sorted(unknown)}")
    values = {k: _blank_to_none(v) for k, v in fields.items()}
    if "term" in values and values["term"] is None:
        raise ValueError("term is required")
    if not values:
        return
    assignments = ", ".join(f"{k} = ?" for k in values)
    with conn:
        conn.execute(
            f"UPDATE entries SET {assignments}, updated_at = ? WHERE id = ?",
            (*values.values(), _now(), entry_id),
        )


def update_example(conn: sqlite3.Connection, example_id: int, sentence: str, translation_native: str) -> None:
    with conn:
        conn.execute(
            "UPDATE examples SET sentence = ?, translation_native = ? WHERE id = ?",
            (sentence.strip(), translation_native.strip(), example_id),
        )


def set_manual_tags(conn: sqlite3.Connection, entry_id: int, names: Iterable[str]) -> None:
    with conn:
        _detach_tags(conn, entry_id, "manual")
        _attach_tags(conn, entry_id, names, "manual")


def delete_entry(conn: sqlite3.Connection, entry_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))


# ---------- srs ----------

def get_srs(conn: sqlite3.Connection, entry_id: int) -> SrsState | None:
    row = conn.execute("SELECT * FROM srs_state WHERE entry_id = ?", (entry_id,)).fetchone()
    if row is None:
        return None
    return SrsState(
        entry_id=row["entry_id"], box=row["box"],
        due_date=date.fromisoformat(row["due_date"]),
        box_streak=row["box_streak"],
        last_reviewed=date.fromisoformat(row["last_reviewed"]) if row["last_reviewed"] else None,
    )


def save_srs(conn: sqlite3.Connection, state: SrsState) -> None:
    with conn:
        conn.execute(
            "INSERT INTO srs_state (entry_id, box, due_date, box_streak, last_reviewed) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(entry_id) DO UPDATE SET "
            "box = excluded.box, due_date = excluded.due_date, "
            "box_streak = excluded.box_streak, last_reviewed = excluded.last_reviewed",
            (state.entry_id, state.box, state.due_date.isoformat(), state.box_streak,
             state.last_reviewed.isoformat() if state.last_reviewed else None),
        )


def reset_srs(conn: sqlite3.Connection, entry_id: int, today: date) -> None:
    save_srs(conn, new_state(entry_id, today))


# ---------- audio ----------

def add_audio(conn: sqlite3.Connection, entry_id: int, kind: str, ref_id: int | None,
              speed: str, file_path: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO audio (entry_id, kind, ref_id, speed, file_path) VALUES (?, ?, ?, ?, ?)",
            (entry_id, kind, ref_id, speed, file_path),
        )


def get_audio(conn: sqlite3.Connection, entry_id: int) -> list[AudioRow]:
    return [
        AudioRow(r["id"], r["kind"], r["ref_id"], r["speed"], r["file_path"])
        for r in conn.execute("SELECT * FROM audio WHERE entry_id = ? ORDER BY id", (entry_id,))
    ]


def clear_audio(conn: sqlite3.Connection, entry_id: int, kind: str | None = None,
                ref_id: int | None = None) -> None:
    with conn:
        if kind is None:
            conn.execute("DELETE FROM audio WHERE entry_id = ?", (entry_id,))
        else:
            conn.execute(
                "DELETE FROM audio WHERE entry_id = ? AND kind = ? AND ref_id IS ?",
                (entry_id, kind, ref_id),
            )


def all_audio_files(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT DISTINCT file_path FROM audio")}


# ---------- library queries ----------

def search_entries(
    conn: sqlite3.Connection, *, text: str = "", language: str | None = None,
    box: str | None = None, tag: str | None = None, status: str | None = None,
) -> list[LibraryRow]:
    sql = (
        "SELECT e.id, e.term, e.meaning_native, e.status, e.created_at, s.box, s.box_streak "
        "FROM entries e LEFT JOIN srs_state s ON s.entry_id = e.id WHERE 1 = 1"
    )
    params: list[object] = []
    if text.strip():
        pattern = like_pattern(text)
        sql += (
            " AND (unaccent(e.term) LIKE ? ESCAPE '\\'"
            " OR unaccent(COALESCE(e.meaning_native, '')) LIKE ? ESCAPE '\\'"
            " OR unaccent(COALESCE(e.context_sentence, '')) LIKE ? ESCAPE '\\'"
            " OR EXISTS (SELECT 1 FROM examples x WHERE x.entry_id = e.id"
            "            AND unaccent(x.sentence) LIKE ? ESCAPE '\\'))"
        )
        params += [pattern] * 4
    if language:
        sql += " AND e.language = ?"
        params.append(language)
    if box == "mastered":
        sql += " AND s.box = 3 AND s.box_streak >= ?"
        params.append(MASTERED_STREAK)
    elif box == "3":
        sql += " AND s.box = 3 AND s.box_streak < ?"
        params.append(MASTERED_STREAK)
    elif box in ("1", "2"):
        sql += " AND s.box = ?"
        params.append(int(box))
    if tag:
        sql += (
            " AND EXISTS (SELECT 1 FROM entry_tags et JOIN tags t ON t.id = et.tag_id"
            "             WHERE et.entry_id = e.id AND t.name = ?)"
        )
        params.append(tag)
    if status:
        sql += " AND e.status = ?"
        params.append(status)
    sql += " ORDER BY e.created_at DESC, e.id DESC"
    return [
        LibraryRow(
            id=r["id"], term=r["term"], meaning_native=r["meaning_native"], status=r["status"],
            created_at=r["created_at"], box=r["box"],
            mastered=r["box"] == 3 and (r["box_streak"] or 0) >= MASTERED_STREAK,
        )
        for r in conn.execute(sql, params)
    ]


def all_tags(conn: sqlite3.Connection) -> list[str]:
    return [
        r[0] for r in conn.execute(
            "SELECT DISTINCT t.name FROM tags t JOIN entry_tags et ON et.tag_id = t.id "
            "ORDER BY t.name COLLATE NOCASE"
        )
    ]


def languages_in_use(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT language FROM entries ORDER BY language")]


# ---------- export ----------

def export_rows(conn: sqlite3.Connection, *, language: str | None,
                include_unenriched: bool) -> list[ExportRow]:
    sql = "SELECT id FROM entries WHERE 1 = 1"
    params: list[object] = []
    if language:
        sql += " AND language = ?"
        params.append(language)
    if not include_unenriched:
        sql += " AND status = 'enriched'"
    sql += " ORDER BY language, created_at, id"
    entry_ids = [r[0] for r in conn.execute(sql, params).fetchall()]
    return [ExportRow(get_entry(conn, eid), get_audio(conn, eid)) for eid in entry_ids]


# ---------- enrichment work queue ----------

def entries_needing_work(conn: sqlite3.Connection) -> list[int]:
    pending = [r[0] for r in conn.execute(
        "SELECT id FROM entries WHERE status = 'pending' ORDER BY id")]
    missing_audio = [r[0] for r in conn.execute(
        "SELECT e.id FROM entries e WHERE e.status = 'enriched' AND "
        "(SELECT COUNT(*) FROM audio a WHERE a.entry_id = e.id) < 2 * ("
        "  1 + (CASE WHEN COALESCE(e.context_sentence, '') <> '' THEN 1 ELSE 0 END)"
        "  + (SELECT COUNT(*) FROM examples x WHERE x.entry_id = e.id"
        "     AND TRIM(x.sentence) <> '')"
        ") ORDER BY e.id")]
    return pending + missing_audio


# ---------- quiz ----------

def due_entry_ids(conn: sqlite3.Connection, today: date, *, language: str) -> list[int]:
    """Enriched entries in `language` whose review is due today or overdue (most overdue first)."""
    return [r[0] for r in conn.execute(
        "SELECT e.id FROM entries e JOIN srs_state s ON s.entry_id = e.id "
        "WHERE e.status = 'enriched' AND e.language = ? AND s.due_date <= ? "
        "ORDER BY s.due_date, e.id",
        (language, today.isoformat()),
    )]


def weak_entry_ids(conn: sqlite3.Connection, since: date, *, language: str) -> list[int]:
    """Scheduled, enriched cards in Box 1 or 2, or missed on a first attempt since `since`."""
    return [r[0] for r in conn.execute(
        "SELECT e.id FROM entries e JOIN srs_state s ON s.entry_id = e.id "
        "WHERE e.status = 'enriched' AND e.language = ? AND (s.box IN (1, 2) OR EXISTS ("
        "  SELECT 1 FROM reviews r WHERE r.entry_id = e.id AND r.first_attempt = 1"
        "  AND r.correct = 0 AND r.reviewed_at >= ?)) "
        "ORDER BY e.id",
        (language, since.isoformat()),
    )]


def scheduled_entry_ids(conn: sqlite3.Connection, *, language: str) -> list[int]:
    """Every enriched card in `language` that is in the review schedule."""
    return [r[0] for r in conn.execute(
        "SELECT e.id FROM entries e JOIN srs_state s ON s.entry_id = e.id "
        "WHERE e.status = 'enriched' AND e.language = ? ORDER BY e.id",
        (language,),
    )]


def count_due(conn: sqlite3.Connection, today: date, *, language: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM entries e JOIN srs_state s ON s.entry_id = e.id "
        "WHERE e.status = 'enriched' AND e.language = ? AND s.due_date <= ?",
        (language, today.isoformat()),
    ).fetchone()[0]


def add_review(conn: sqlite3.Connection, entry_id: int, quiz_mode: str, *, correct: bool,
               first_attempt: bool, reviewed_at: str | None = None) -> None:
    with conn:
        conn.execute(
            "INSERT INTO reviews (entry_id, reviewed_at, quiz_mode, correct, first_attempt) "
            "VALUES (?, ?, ?, ?, ?)",
            (entry_id, reviewed_at or _now(), quiz_mode, int(correct), int(first_attempt)),
        )


def mark_quiz_day_completed(conn: sqlite3.Connection, day: date, *, language: str) -> None:
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO quiz_days (day, language, completed_at) VALUES (?, ?, ?)",
            (day.isoformat(), language, _now()),
        )


def quiz_day_completed(conn: sqlite3.Connection, day: date, *, language: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM quiz_days WHERE day = ? AND language = ?", (day.isoformat(), language)
    ).fetchone() is not None


# ---------- dashboard ----------

def words_per_language(conn: sqlite3.Connection) -> dict[str, int]:
    return {r[0]: r[1] for r in conn.execute(
        "SELECT language, COUNT(*) FROM entries GROUP BY language ORDER BY language")}


def created_dates(conn: sqlite3.Connection, *, language: str) -> dict[int, date]:
    return {r[0]: date.fromisoformat(r[1][:10]) for r in conn.execute(
        "SELECT id, created_at FROM entries WHERE language = ?", (language,))}


def first_attempt_answers(conn: sqlite3.Connection, *, language: str) -> list[tuple[int, date, bool]]:
    return [(r[0], date.fromisoformat(r[1][:10]), bool(r[2])) for r in conn.execute(
        "SELECT r.entry_id, r.reviewed_at, r.correct FROM reviews r "
        "JOIN entries e ON e.id = r.entry_id "
        "WHERE r.first_attempt = 1 AND e.language = ? ORDER BY r.reviewed_at, r.id",
        (language,))]


def first_try_counts(conn: sqlite3.Connection, since: date, *, language: str) -> tuple[int, int]:
    """(correct, total) first attempts in `language` reviewed on or after `since`."""
    row = conn.execute(
        "SELECT COALESCE(SUM(r.correct), 0), COUNT(*) FROM reviews r "
        "JOIN entries e ON e.id = r.entry_id "
        "WHERE r.first_attempt = 1 AND e.language = ? AND r.reviewed_at >= ?",
        (language, since.isoformat()),
    ).fetchone()
    return row[0], row[1]


def completed_quiz_days(conn: sqlite3.Connection, *, language: str) -> set[date]:
    return {date.fromisoformat(r[0]) for r in conn.execute(
        "SELECT day FROM quiz_days WHERE language = ?", (language,))}


def srs_box_rows(conn: sqlite3.Connection, *, language: str) -> list[tuple[int, int]]:
    """(box, box_streak) for every scheduled, enriched card in `language`."""
    return [(r[0], r[1]) for r in conn.execute(
        "SELECT s.box, s.box_streak FROM srs_state s JOIN entries e ON e.id = s.entry_id "
        "WHERE e.status = 'enriched' AND e.language = ?", (language,))]


def count_scheduled(conn: sqlite3.Connection, *, language: str) -> int:
    """Enriched cards in `language` that are in the review schedule at all."""
    return conn.execute(
        "SELECT COUNT(*) FROM srs_state s JOIN entries e ON e.id = s.entry_id "
        "WHERE e.status = 'enriched' AND e.language = ?", (language,)
    ).fetchone()[0]
