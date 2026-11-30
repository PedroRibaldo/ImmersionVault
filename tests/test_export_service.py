import csv
import json
import sqlite3
import zipfile
from datetime import date

import pytest

from immersionvault import export_service
from immersionvault.db import repo

TODAY = date(2026, 12, 1)


def make(conn, term, *, language="es", sentence=None, meaning='m, "quoted"\nline2', tags=()):
    eid = repo.add_entry(conn, language=language, native_language="pt-BR", term=term,
                         context_sentence=sentence, manual_tags=tags)
    repo.apply_enrichment(conn, eid, meaning_native=meaning, grammar_notes="g",
                          examples=[("Uno, dos.", "Um, dois."), ("Tres.", "Três.")],
                          auto_tags=["noun", "informal"], voice_region_if_unset=None, today=TODAY)
    return eid


def rows(conn, language="es"):
    return repo.export_rows(conn, language=language, include_unenriched=False)


def test_csv_round_trip_with_accents_commas_and_newlines(conn, tmp_path):
    make(conn, "canción", sentence="Una canción, por favor.", tags=["music", "a b"])
    out = tmp_path / "out.csv"
    assert export_service.export_csv(rows(conn), out) == 1
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM so Excel reads UTF-8
    with out.open(encoding="utf-8-sig", newline="") as f:
        header, record = list(csv.reader(f))
    assert header == export_service.CSV_COLUMNS
    d = dict(zip(header, record))
    assert d["term"] == "canción" and d["meaning"] == 'm, "quoted"\nline2'
    assert d["context_sentence"] == "Una canción, por favor."
    assert d["example1"] == "Uno, dos." and d["example2_translation"] == "Três."
    assert d["tags"] == "a b, music" and d["auto_tags"] == "informal, noun"
    assert (d["language"], d["native_language"], d["status"]) == ("es", "pt-BR", "enriched")
    assert not (tmp_path / "out.csv.tmp").exists()


def test_failed_csv_write_leaves_no_file(conn, tmp_path, monkeypatch):
    make(conn, "hola")

    def boom(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(export_service.csv, "writer", boom)
    with pytest.raises(OSError):
        export_service.export_csv(rows(conn), tmp_path / "x.csv")
    assert list(tmp_path.iterdir()) == []


def read_apkg(path, work):
    with zipfile.ZipFile(path) as z:
        z.extract("collection.anki2", work)
        media = json.loads(z.read("media"))
    db = sqlite3.connect(work / "collection.anki2")
    notes = db.execute("SELECT guid, flds, tags FROM notes ORDER BY id").fetchall()
    decks = db.execute("SELECT decks FROM col").fetchone()[0]
    db.close()
    return media, notes, decks


def fields_of(note):
    return dict(zip(export_service.FIELDS, note[1].split("\x1f")))


def test_apkg_contains_note_fields_audio_and_deck(conn, tmp_path):
    eid = make(conn, "hola", sentence="¡Hola, Juan!", tags=["greeting phrase"])
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    (audio_dir / "t.mp3").write_bytes(b"x")
    (audio_dir / "c.mp3").write_bytes(b"y")
    repo.add_audio(conn, eid, "term", None, "normal", "t.mp3")
    repo.add_audio(conn, eid, "context", None, "normal", "c.mp3")
    out = tmp_path / "deck.apkg"
    assert export_service.export_apkg(rows(conn), out, audio_dir) == 1
    media, notes, decks = read_apkg(out, tmp_path / "x")
    assert sorted(media.values()) == ["c.mp3", "t.mp3"]
    [note] = notes
    f = fields_of(note)
    assert f["Term"] == "hola" and "<span" in f["Sentence"] and "Hola</span>" in f["Sentence"]
    assert f["TermAudio"] == "[sound:t.mp3]" and f["SentenceAudio"] == "[sound:c.mp3]"
    assert f["Meaning"] == 'm, "quoted"\nline2'  # html.escape(quote=False) keeps quotes
    assert (f["Language"], f["NativeLanguage"]) == ("Spanish", "Brazilian Portuguese")
    assert "greeting_phrase" in note[2].split() and "noun" in note[2].split()
    assert "ImmersionVault::Spanish" in decks
    assert not (tmp_path / "deck.apkg.tmp").exists()


def test_apkg_skips_missing_audio_and_can_omit_audio(conn, tmp_path):
    eid = make(conn, "hola", sentence="Hola.")
    (tmp_path / "c.mp3").write_bytes(b"y")
    repo.add_audio(conn, eid, "term", None, "normal", "gone.mp3")
    repo.add_audio(conn, eid, "context", None, "normal", "c.mp3")
    out = tmp_path / "a.apkg"
    export_service.export_apkg(rows(conn), out, tmp_path)
    media, notes, _ = read_apkg(out, tmp_path / "a")
    assert list(media.values()) == ["c.mp3"] and fields_of(notes[0])["TermAudio"] == ""
    export_service.export_apkg(rows(conn), out, tmp_path, include_audio=False)
    media, notes, _ = read_apkg(out, tmp_path / "b")
    assert media == {} and fields_of(notes[0])["SentenceAudio"] == ""


def test_note_guid_is_stable_across_exports(conn, tmp_path):
    make(conn, "hola")
    a, b = tmp_path / "a.apkg", tmp_path / "b.apkg"
    export_service.export_apkg(rows(conn), a, tmp_path)
    export_service.export_apkg(rows(conn), b, tmp_path)
    assert read_apkg(a, tmp_path / "1")[1][0][0] == read_apkg(b, tmp_path / "2")[1][0][0]


def test_all_languages_get_one_deck_each(conn, tmp_path):
    make(conn, "hola")
    make(conn, "ciao", language="it")
    out = tmp_path / "all.apkg"
    export_service.export_apkg(repo.export_rows(conn, language=None, include_unenriched=False),
                               out, tmp_path)
    _, notes, decks = read_apkg(out, tmp_path / "x")
    assert len(notes) == 2
    assert "ImmersionVault::Spanish" in decks and "ImmersionVault::Italian" in decks


def test_deck_ids_are_stable_and_distinct():
    assert export_service.deck_id("es") == export_service.deck_id("es")
    assert len({export_service.deck_id(c) for c in ("es", "en", "it")}) == 3
