from datetime import date

from immersionvault.db import repo

TODAY = date(2026, 12, 1)


def make(conn, term, *, language="es", enrich=True):
    eid = repo.add_entry(conn, language=language, native_language="pt-BR", term=term)
    if enrich:
        repo.apply_enrichment(conn, eid, meaning_native="m", grammar_notes="",
                              examples=[("A.", "a"), ("B.", "b")], auto_tags=["noun"],
                              voice_region_if_unset=None, today=TODAY)
    return eid


def ids(rows):
    return [r.entry.id for r in rows]


def test_export_rows_filters_language_and_status(conn):
    a = make(conn, "hola")
    b = make(conn, "ciao", language="it")
    c = make(conn, "pendiente", enrich=False)
    assert ids(repo.export_rows(conn, language="es", include_unenriched=False)) == [a]
    assert ids(repo.export_rows(conn, language="es", include_unenriched=True)) == [a, c]
    assert set(ids(repo.export_rows(conn, language=None, include_unenriched=False))) == {a, b}


def test_export_rows_carry_examples_tags_and_audio(conn):
    a = make(conn, "hola")
    repo.add_audio(conn, a, "term", None, "normal", "x.mp3")
    [row] = repo.export_rows(conn, language="es", include_unenriched=False)
    assert len(row.entry.examples) == 2
    assert [t.name for t in row.entry.tags] == ["noun"]
    assert [a.file_path for a in row.audio] == ["x.mp3"]
