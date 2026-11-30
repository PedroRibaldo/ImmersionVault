"""Saving edits from the card detail view, including audio invalidation rules."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from immersionvault.db import repo


@dataclass(frozen=True)
class ExampleEdit:
    id: int
    sentence: str
    translation_native: str


@dataclass(frozen=True)
class CardEdits:
    term: str
    context_sentence: str | None
    source: str | None
    meaning_native: str | None
    grammar_notes: str | None
    voice_region: str | None
    manual_tags: list[str]
    examples: list[ExampleEdit]


def save_card(conn: sqlite3.Connection, entry_id: int, edits: CardEdits) -> bool:
    """Persist edits. Returns True when the background worker must run."""
    old = repo.get_entry(conn, entry_id)
    if old is None:
        raise ValueError(f"entry {entry_id} does not exist")
    needs_work = False

    if edits.voice_region != old.voice_region:
        repo.clear_audio(conn, entry_id)
        needs_work = True
    else:
        if edits.term.strip() != old.term:
            repo.clear_audio(conn, entry_id, "term", None)
            needs_work = True
        if (edits.context_sentence or None) != old.context_sentence:
            repo.clear_audio(conn, entry_id, "context", None)
            needs_work = True
        previous = {ex.id: ex for ex in old.examples}
        for ex in edits.examples:
            prev = previous.get(ex.id)
            if prev is not None and prev.sentence != ex.sentence.strip():
                repo.clear_audio(conn, entry_id, "example", ex.id)
                needs_work = True

    repo.update_entry_fields(
        conn, entry_id, term=edits.term, context_sentence=edits.context_sentence,
        source=edits.source, meaning_native=edits.meaning_native, grammar_notes=edits.grammar_notes,
        voice_region=edits.voice_region,
    )
    for ex in edits.examples:
        repo.update_example(conn, ex.id, ex.sentence, ex.translation_native)
    repo.set_manual_tags(conn, entry_id, edits.manual_tags)

    if old.context_sentence is None and edits.context_sentence:
        repo.set_pending(conn, entry_id)
        needs_work = True
    return needs_work


def reenrich_in(conn: sqlite3.Connection, entry_id: int, native_language: str) -> None:
    """Ask Gemini again, writing the meaning and translations in `native_language`."""
    repo.set_native_language(conn, entry_id, native_language)
    repo.set_pending(conn, entry_id)
