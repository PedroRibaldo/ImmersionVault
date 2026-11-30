"""Enrichment orchestration. Qt-free so it can be unit-tested; see worker.py for threading."""
from __future__ import annotations

import sqlite3
from datetime import date
from enum import Enum
from pathlib import Path

from immersionvault.config import Settings
from immersionvault.db import repo
from immersionvault.enrichment import gemini, tts
from immersionvault.languages import TARGETS, native, region_from_label, voice_for

MAX_INVALID_ATTEMPTS = 2
BASE_DELAY_SECONDS = 60
MAX_DELAY_SECONDS = 30 * 60


class Outcome(Enum):
    DONE = "done"
    RETRY_LATER = "retry_later"
    FAILED = "failed"
    NEEDS_KEY = "needs_key"


def next_delay_seconds(attempt: int) -> int:
    return min(BASE_DELAY_SECONDS * (2 ** attempt), MAX_DELAY_SECONDS)


def auto_tags_for(result: gemini.Enrichment) -> list[str]:
    tags: list[str] = []
    if result.part_of_speech.strip():
        tags.append(result.part_of_speech.strip().lower())
    if result.register and result.register != "neutral":
        tags.append(result.register)
    if result.region:
        tags.append(result.region)
    return tags


def candidate_models(configured: str) -> list[str]:
    """The configured model first, then fallbacks (without duplicates)."""
    return [configured, *(m for m in gemini.FALLBACK_MODELS if m != configured)]


def _enrich_text(conn, entry: repo.Entry, settings: Settings, enrich_fn, today: date) -> Outcome | None:
    """Returns an Outcome to stop with, or None when text enrichment succeeded.

    Busy (503/429/timeout) or retired (404) models fall through to the next candidate.
    An invalid response is retried on the same model; the second one marks the entry failed.
    """
    target = TARGETS.get(entry.language)
    if target is None:
        repo.mark_failed(conn, entry.id, f"Unsupported target language: {entry.language}")
        return Outcome.FAILED
    native_language = native(entry.native_language)
    invalid_errors = 0
    models = candidate_models(settings.gemini_model)
    index = 0
    while index < len(models):
        try:
            result = enrich_fn(
                entry.term, entry.context_sentence,
                api_key=settings.gemini_api_key, model=models[index],
                target=target, native=native_language,
            )
        except gemini.AuthError:
            repo.note_pending_reason(conn, entry.id,
                                     "Add a Gemini API key in Settings to get meanings.")
            return Outcome.NEEDS_KEY
        except (gemini.RateLimited, gemini.NetworkError, gemini.ModelUnavailable):
            index += 1
            continue
        except gemini.InvalidResponse as exc:
            invalid_errors += 1
            if invalid_errors >= MAX_INVALID_ATTEMPTS:
                repo.mark_failed(conn, entry.id, f"Gemini returned an invalid response: {exc}")
                return Outcome.FAILED
            continue
        repo.apply_enrichment(
            conn, entry.id,
            meaning_native=result.meaning, grammar_notes=result.grammar_notes,
            examples=result.examples, auto_tags=auto_tags_for(result),
            voice_region_if_unset=region_from_label(entry.language, result.region),
            today=today,
        )
        return None
    repo.note_pending_reason(
        conn, entry.id,
        "Gemini is busy or unreachable right now; ImmersionVault will retry automatically.",
    )
    return Outcome.RETRY_LATER


def fill_missing_audio(conn: sqlite3.Connection, entry_id: int, settings: Settings,
                       audio_dir: Path, *, synth_fn=tts.synthesize) -> int:
    entry = repo.get_entry(conn, entry_id)
    if entry is None or entry.language not in TARGETS:
        return 0
    region_pref, gender = settings.voice_pref(entry.language)
    voice = voice_for(entry.language, entry.voice_region or region_pref, gender)
    existing = {(a.kind, a.ref_id, a.speed) for a in repo.get_audio(conn, entry_id)}
    failures = 0
    for target in tts.audio_targets(entry):
        for speed in ("normal", "slow"):
            if (target.kind, target.ref_id, speed) in existing:
                continue
            try:
                path = synth_fn(target.text, voice, speed, audio_dir)
            except tts.TtsError:
                failures += 1
                continue
            repo.add_audio(conn, entry_id, target.kind, target.ref_id, speed, Path(path).name)
    return failures


def process_entry(conn: sqlite3.Connection, entry_id: int, settings: Settings, audio_dir: Path,
                  *, enrich_fn=gemini.enrich, synth_fn=tts.synthesize,
                  today: date | None = None) -> Outcome:
    entry = repo.get_entry(conn, entry_id)
    if entry is None:
        return Outcome.DONE
    if entry.status == "failed":
        return Outcome.FAILED
    if entry.status == "pending":
        stop = _enrich_text(conn, entry, settings, enrich_fn, today or date.today())
        if stop is not None:
            # Term/sentence audio comes from edge-tts and does not need Gemini.
            fill_missing_audio(conn, entry_id, settings, audio_dir, synth_fn=synth_fn)
            return stop
    failures = fill_missing_audio(conn, entry_id, settings, audio_dir, synth_fn=synth_fn)
    return Outcome.RETRY_LATER if failures else Outcome.DONE
