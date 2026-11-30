"""CSV and Anki (.apkg) export of cards. Qt-free; the dialog lives in ui/export_dialog.py."""
from __future__ import annotations

import csv
import html
import zlib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import genanki

from immersionvault.db.repo import Entry, ExportRow
from immersionvault.languages import native_name, target_name
from immersionvault.text_utils import highlight_html

CSV_COLUMNS = [
    "term", "language", "native_language", "meaning", "grammar_notes", "context_sentence",
    "source", "example1", "example1_translation", "example2", "example2_translation",
    "tags", "auto_tags", "status", "created_at",
]


@dataclass(frozen=True)
class ExportOptions:
    fmt: str                      # "apkg" | "csv"
    language: str | None          # None = all languages
    include_unenriched: bool = False
    include_audio: bool = True    # Anki only


@contextmanager
def _atomic(path: Path) -> Iterator[Path]:
    """Yield a temp path next to `path`; rename it into place on success, delete it on failure."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        yield tmp
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _example(entry: Entry, index: int) -> tuple[str, str]:
    if index < len(entry.examples):
        ex = entry.examples[index]
        return ex.sentence, ex.translation_native
    return "", ""


def _tags(entry: Entry, kind: str) -> list[str]:
    return [t.name for t in entry.tags if t.kind == kind]


def csv_record(entry: Entry) -> list[str]:
    ex1, ex2 = _example(entry, 0), _example(entry, 1)
    return [
        entry.term, entry.language, entry.native_language, entry.meaning_native or "",
        entry.grammar_notes or "", entry.context_sentence or "", entry.source or "",
        ex1[0], ex1[1], ex2[0], ex2[1],
        ", ".join(_tags(entry, "manual")), ", ".join(_tags(entry, "auto")),
        entry.status, entry.created_at,
    ]


def export_csv(rows: Sequence[ExportRow], path: Path) -> int:
    with _atomic(path) as tmp:
        with tmp.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_COLUMNS)
            for row in rows:
                writer.writerow(csv_record(row.entry))
    return len(rows)


# ---------- Anki ----------

HIGHLIGHT = "#2a9d8f"
MODEL_ID = 1733001001          # fixed forever: Anki matches note types by id
DECK_ID_BASE = 1733100000

FIELDS = [
    "Term", "Meaning", "GrammarNotes", "Sentence", "Source",
    "Example1", "Example1Translation", "Example2", "Example2Translation",
    "AutoTags", "TermAudio", "SentenceAudio", "Language", "NativeLanguage",
]

FRONT = """<div class="term">{{Term}}</div>
{{#Sentence}}<div class="sentence">{{Sentence}}</div>{{/Sentence}}
{{TermAudio}}"""

BACK = """{{FrontSide}}
<hr id="answer">
<div class="meaning">{{Meaning}}</div>
{{#GrammarNotes}}<div class="notes">{{GrammarNotes}}</div>{{/GrammarNotes}}
{{#Example1}}<div class="example">{{Example1}}<br><span class="tr">{{Example1Translation}}</span></div>{{/Example1}}
{{#Example2}}<div class="example">{{Example2}}<br><span class="tr">{{Example2Translation}}</span></div>{{/Example2}}
{{#AutoTags}}<div class="meta">{{AutoTags}}</div>{{/AutoTags}}
{{SentenceAudio}}"""

CSS = """.card { font-family: "Segoe UI", sans-serif; font-size: 18px; text-align: center; }
.term { font-size: 28px; font-weight: 600; }
.sentence { margin-top: 10px; color: #555; }
.meaning { font-size: 20px; margin-top: 6px; }
.notes, .meta { margin-top: 8px; color: #777; font-size: 15px; }
.example { margin-top: 10px; font-style: italic; }
.example .tr { font-style: normal; color: #777; }"""

MODEL = genanki.Model(
    MODEL_ID, "ImmersionVault",
    fields=[{"name": name} for name in FIELDS],
    templates=[{"name": "Recognition", "qfmt": FRONT, "afmt": BACK}],
    css=CSS,
)


def deck_id(language: str) -> int:
    return DECK_ID_BASE + zlib.crc32(language.encode("utf-8")) % 100_000


def note_guid(entry: Entry) -> str:
    return genanki.guid_for("immersionvault", entry.id, entry.created_at)


def anki_tag(name: str) -> str:
    """Anki tags cannot contain spaces."""
    return "_".join(name.split())


def _esc(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def _audio_file(row: ExportRow, kind: str, audio_dir: Path) -> Path | None:
    for a in row.audio:
        if a.kind == kind and a.ref_id is None and a.speed == "normal":
            path = audio_dir / a.file_path
            if path.exists():
                return path
    return None


def anki_fields(row: ExportRow, audio_dir: Path, include_audio: bool) -> tuple[list[str], list[Path]]:
    entry = row.entry
    media: list[Path] = []

    def sound(kind: str) -> str:
        path = _audio_file(row, kind, audio_dir) if include_audio else None
        if path is None:
            return ""
        media.append(path)
        return f"[sound:{path.name}]"

    sentence = (highlight_html(entry.context_sentence, entry.term, HIGHLIGHT)
                if entry.context_sentence else "")
    ex1, ex2 = _example(entry, 0), _example(entry, 1)
    fields = [
        _esc(entry.term), _esc(entry.meaning_native), _esc(entry.grammar_notes), sentence,
        _esc(entry.source), _esc(ex1[0]), _esc(ex1[1]), _esc(ex2[0]), _esc(ex2[1]),
        _esc(", ".join(_tags(entry, "auto"))), sound("term"), sound("context"),
        _esc(target_name(entry.language)), _esc(native_name(entry.native_language)),
    ]
    return fields, media


def export_apkg(rows: Sequence[ExportRow], path: Path, audio_dir: Path,
                include_audio: bool = True) -> int:
    decks: dict[str, genanki.Deck] = {}
    media: dict[str, Path] = {}
    for row in rows:
        entry = row.entry
        deck = decks.get(entry.language)
        if deck is None:
            deck = decks[entry.language] = genanki.Deck(
                deck_id(entry.language), f"ImmersionVault::{target_name(entry.language)}")
        fields, files = anki_fields(row, audio_dir, include_audio)
        for f in files:
            media[f.name] = f
        deck.add_note(genanki.Note(model=MODEL, fields=fields, guid=note_guid(entry),
                                   tags=[anki_tag(t.name) for t in entry.tags]))
    with _atomic(path) as tmp:
        genanki.Package(list(decks.values()),
                        media_files=[str(p) for p in media.values()]).write_to_file(str(tmp))
    return len(rows)
