"""edge-tts synthesis with a content-hash file cache."""
from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from pathlib import Path

import edge_tts

from immersionvault.db.repo import Entry

RATES = {"normal": "+0%", "slow": "-25%"}


class TtsError(Exception):
    """Audio could not be generated."""


@dataclass(frozen=True)
class AudioTarget:
    kind: str
    ref_id: int | None
    text: str


def audio_targets(entry: Entry) -> list[AudioTarget]:
    targets = [AudioTarget("term", None, entry.term)]
    if entry.context_sentence and entry.context_sentence.strip():
        targets.append(AudioTarget("context", None, entry.context_sentence))
    for ex in entry.examples:
        if ex.sentence.strip():
            targets.append(AudioTarget("example", ex.id, ex.sentence))
    return targets


def audio_filename(text: str, voice: str, speed: str) -> str:
    digest = hashlib.sha1(f"{text}\x1f{voice}\x1f{speed}".encode("utf-8")).hexdigest()
    return f"{digest}.mp3"


def synthesize(text: str, voice: str, speed: str, out_dir: Path, *, communicate_cls=None) -> Path:
    communicate_cls = communicate_cls or edge_tts.Communicate
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / audio_filename(text, voice, speed)
    if path.exists() and path.stat().st_size > 0:
        return path
    partial = path.with_suffix(".part")
    try:
        asyncio.run(communicate_cls(text, voice, rate=RATES[speed]).save(str(partial)))
    except Exception as exc:  # edge-tts raises a variety of network/service errors
        partial.unlink(missing_ok=True)
        raise TtsError(str(exc)) from exc
    if not partial.exists() or partial.stat().st_size == 0:
        partial.unlink(missing_ok=True)
        raise TtsError("edge-tts produced no audio")
    partial.replace(path)
    return path


def cleanup_orphans(audio_dir: Path, referenced: set[str]) -> int:
    if not audio_dir.exists():
        return 0
    removed = 0
    for file in audio_dir.glob("*.mp3"):
        if file.name not in referenced:
            file.unlink(missing_ok=True)
            removed += 1
    return removed
