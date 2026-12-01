"""Builds quiz sessions from the database and applies answers. Qt-free."""
from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from immersionvault.db import repo
from immersionvault.srs.scheduler import MAX_BOX, apply_answer, new_state
from immersionvault.srs.session import AnswerResult, QuizCard, QuizSession

PRACTICE_SIZE = 20
PRACTICE_LOOKBACK_DAYS = 7


@dataclass(frozen=True)
class SentenceOption:
    text: str
    translation: str | None                                   # only for Gemini examples
    audio: dict[str, Path] = field(default_factory=dict)      # speed -> file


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


def sentence_pool(entry: repo.Entry, files: dict[tuple, Path]) -> list[SentenceOption]:
    """The captured sentence (if any) followed by every non-empty AI example."""
    pool = []
    if entry.context_sentence and entry.context_sentence.strip():
        pool.append(SentenceOption(entry.context_sentence, None, _pick(files, "context", None)))
    for ex in entry.examples:
        if ex.sentence.strip():
            pool.append(SentenceOption(ex.sentence, ex.translation_native or None,
                                       _pick(files, "example", ex.id)))
    return pool


def choose_prompts(pool: list[SentenceOption], count: int,
                   rng: random.Random) -> list[tuple[str, SentenceOption | None]]:
    """(mode, sentence) per prompt; later prompts avoid modes and sentences already used."""
    with_audio = [o for o in pool if "normal" in o.audio]
    modes = available_modes(has_sentence=bool(pool), has_sentence_audio=bool(with_audio))
    chosen: list[tuple[str, SentenceOption | None]] = []
    for _ in range(count):
        used_modes = {m for m, _ in chosen}
        used_items = [o for _, o in chosen if o is not None]
        mode = rng.choice([m for m in modes if m not in used_modes] or modes)
        candidates = with_audio if mode == "listen" else pool
        fresh = [o for o in candidates if o not in used_items] or candidates
        chosen.append((mode, rng.choice(fresh) if fresh else None))
    return chosen


def prompts_for_box(box: int) -> int:
    return 1 if box >= MAX_BOX else 2


def build_prompts(conn: sqlite3.Connection, entry_id: int, audio_dir: Path,
                  rng: random.Random, count: int) -> list[QuizCard]:
    entry = repo.get_entry(conn, entry_id)
    if entry is None:
        return []
    files = _audio_files(conn, entry_id, audio_dir)
    term_audio = _pick(files, "term", None)
    return [
        QuizCard(
            entry_id=entry.id, mode=mode, term=entry.term,
            meaning_native=entry.meaning_native or "", grammar_notes=entry.grammar_notes or "",
            sentence=item.text if item else None,
            sentence_translation=item.translation if item else None,
            sentence_audio=item.audio if item else {}, term_audio=term_audio,
            prompt_index=index, prompts_for_card=count,
        )
        for index, (mode, item) in enumerate(choose_prompts(sentence_pool(entry, files), count, rng))
    ]


def order_prompts(groups: list[list[QuizCard]], rng: random.Random) -> list[QuizCard]:
    """All first prompts (shuffled), then all second prompts (shuffled), never touching."""
    firsts = [g[0] for g in groups if g]
    seconds = [c for g in groups for c in g[1:]]
    rng.shuffle(firsts)
    rng.shuffle(seconds)
    if firsts and len(seconds) > 1 and firsts[-1].entry_id == seconds[0].entry_id:
        seconds.append(seconds.pop(0))
    return firsts + seconds


def build_session(conn: sqlite3.Connection, audio_dir: Path, today: date, *, language: str,
                  rng: random.Random | None = None) -> QuizSession:
    rng = rng or random.Random()
    groups = []
    for eid in repo.due_entry_ids(conn, today, language=language):
        state = repo.get_srs(conn, eid)
        groups.append(build_prompts(conn, eid, audio_dir, rng, prompts_for_box(state.box if state else 1)))
    return QuizSession(order_prompts(groups, rng))


def record_answer(conn: sqlite3.Connection, result: AnswerResult, today: date) -> None:
    """Log every answer; only a decided card outcome moves the card between boxes."""
    if repo.get_entry(conn, result.entry_id) is None:
        return  # deleted while the session was open
    repo.add_review(conn, result.entry_id, result.quiz_mode,
                    correct=result.correct, first_attempt=result.first_attempt)
    if result.card_outcome is not None:
        state = repo.get_srs(conn, result.entry_id) or new_state(result.entry_id, today)
        repo.save_srs(conn, apply_answer(state, result.card_outcome, today))


def practice_entry_ids(conn: sqlite3.Connection, today: date, *, language: str,
                       rng: random.Random, size: int = PRACTICE_SIZE) -> list[int]:
    """Weak cards first (shuffled, capped), topped up with random scheduled cards."""
    since = today - timedelta(days=PRACTICE_LOOKBACK_DAYS)
    weak = repo.weak_entry_ids(conn, since, language=language)
    rng.shuffle(weak)
    picked = weak[:size]
    if len(picked) < size:
        chosen = set(picked)
        rest = [eid for eid in repo.scheduled_entry_ids(conn, language=language) if eid not in chosen]
        rng.shuffle(rest)
        picked += rest[:size - len(picked)]
    return picked


def build_practice_session(conn: sqlite3.Connection, audio_dir: Path, today: date, *,
                           language: str, rng: random.Random | None = None,
                           size: int = PRACTICE_SIZE) -> QuizSession:
    """One prompt per card; never recorded (the view skips record_answer for practice)."""
    rng = rng or random.Random()
    prompts = [p for eid in practice_entry_ids(conn, today, language=language, rng=rng, size=size)
               for p in build_prompts(conn, eid, audio_dir, rng, 1)]
    rng.shuffle(prompts)
    return QuizSession(prompts, practice=True)
