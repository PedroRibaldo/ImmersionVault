"""Builds daily quiz sessions from the database and applies answers. Qt-free."""
from __future__ import annotations

import random
import sqlite3
from datetime import date
from pathlib import Path

from immersionvault.db import repo
from immersionvault.srs.scheduler import apply_answer, new_state
from immersionvault.srs.session import AnswerResult, QuizCard, QuizSession


def available_modes(*, has_sentence: bool, has_sentence_audio: bool) -> list[str]:
    modes = ["flashcard"]
    if has_sentence:
        modes.append("context")
    if has_sentence_audio:
        modes.append("listen")
    return modes


def _audio_files(conn: sqlite3.Connection, entry_id: int, audio_dir: Path) -> dict[tuple, Path]:
    """(kind, ref_id, speed) -> existing file path."""
    files = {}
    for a in repo.get_audio(conn, entry_id):
        path = audio_dir / a.file_path
        if path.exists():
            files[(a.kind, a.ref_id, a.speed)] = path
    return files


def _pick(files: dict[tuple, Path], kind: str, ref_id: int | None) -> dict[str, Path]:
    return {speed: files[(kind, ref_id, speed)]
            for speed in ("normal", "slow") if (kind, ref_id, speed) in files}


def build_card(conn: sqlite3.Connection, entry_id: int, audio_dir: Path,
               rng: random.Random) -> QuizCard | None:
    entry = repo.get_entry(conn, entry_id)
    if entry is None:
        return None
    files = _audio_files(conn, entry_id, audio_dir)
    sentence, translation, sentence_audio = None, None, {}
    if entry.context_sentence:
        sentence, sentence_audio = entry.context_sentence, _pick(files, "context", None)
    else:
        example = next((ex for ex in entry.examples if ex.sentence.strip()), None)
        if example is not None:
            sentence, translation = example.sentence, example.translation_native or None
            sentence_audio = _pick(files, "example", example.id)
    modes = available_modes(has_sentence=sentence is not None,
                            has_sentence_audio="normal" in sentence_audio)
    return QuizCard(
        entry_id=entry.id, mode=rng.choice(modes), term=entry.term,
        meaning_native=entry.meaning_native or "", grammar_notes=entry.grammar_notes or "",
        sentence=sentence, sentence_translation=translation,
        sentence_audio=sentence_audio, term_audio=_pick(files, "term", None),
    )


def build_session(conn: sqlite3.Connection, audio_dir: Path, today: date, *, language: str,
                  rng: random.Random | None = None) -> QuizSession:
    rng = rng or random.Random()
    cards = [c for c in (build_card(conn, eid, audio_dir, rng)
                         for eid in repo.due_entry_ids(conn, today, language=language))
             if c is not None]
    rng.shuffle(cards)
    return QuizSession(cards)


def record_answer(conn: sqlite3.Connection, result: AnswerResult, today: date) -> None:
    """Log every answer; only first attempts move the card between boxes."""
    if repo.get_entry(conn, result.entry_id) is None:
        return  # deleted while the session was open
    repo.add_review(conn, result.entry_id, result.quiz_mode,
                    correct=result.correct, first_attempt=result.first_attempt)
    if result.first_attempt:
        state = repo.get_srs(conn, result.entry_id) or new_state(result.entry_id, today)
        repo.save_srs(conn, apply_answer(state, result.correct, today))
