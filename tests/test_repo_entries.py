from datetime import date

import pytest

from immersionvault.db import repo

TODAY = date(2026, 12, 1)


def enrich(conn, entry_id, **overrides):
    kwargs = dict(
        meaning_native="olá", grammar_notes="interjeição",
        examples=[("¡Hola, Juan!", "Olá, Juan!"), ("Hola a todos.", "Olá a todos.")],
        auto_tags=["interjection"], voice_region_if_unset=None, today=TODAY,
    )
    kwargs.update(overrides)
    repo.apply_enrichment(conn, entry_id, **kwargs)


def test_add_and_get_entry(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="  chévere ", context_sentence="¡Qué chévere!",
                         source="Show S1", manual_tags=["Show"])
    e = repo.get_entry(conn, eid)
    assert e.term == "chévere"
    assert e.context_sentence == "¡Qué chévere!"
    assert e.status == "pending"
    assert e.voice_region is None
    assert [(t.name, t.kind) for t in e.tags] == [("Show", "manual")]


def test_blank_optional_fields_stored_as_null(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x", context_sentence="  ", source="")
    e = repo.get_entry(conn, eid)
    assert e.context_sentence is None and e.source is None


def test_blank_term_rejected(conn):
    with pytest.raises(ValueError):
        repo.add_entry(conn, language="es", native_language="pt-BR", term="   ")


def test_get_missing_entry_returns_none(conn):
    assert repo.get_entry(conn, 999) is None


def test_apply_enrichment_sets_fields_examples_tags_and_srs(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", manual_tags=["mine"])
    enrich(conn, eid)
    e = repo.get_entry(conn, eid)
    assert e.status == "enriched"
    assert e.meaning_native == "olá"
    assert [(x.position, x.sentence) for x in e.examples] == [(1, "¡Hola, Juan!"), (2, "Hola a todos.")]
    assert {(t.name, t.kind) for t in e.tags} == {("mine", "manual"), ("interjection", "auto")}
    srs = repo.get_srs(conn, eid)
    assert (srs.box, srs.due_date) == (1, TODAY)


def test_reenrichment_replaces_auto_tags_keeps_manual_and_srs(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", manual_tags=["mine"])
    enrich(conn, eid)
    conn.execute("UPDATE srs_state SET box = 2 WHERE entry_id = ?", (eid,))
    enrich(conn, eid, auto_tags=["slang"], examples=[("A.", "a"), ("B.", "b")])
    e = repo.get_entry(conn, eid)
    assert {(t.name, t.kind) for t in e.tags} == {("mine", "manual"), ("slang", "auto")}
    assert [x.sentence for x in e.examples] == ["A.", "B."]
    assert repo.get_srs(conn, eid).box == 2


def test_voice_region_only_set_when_unset(conn):
    a = repo.add_entry(conn, language="es", native_language="pt-BR", term="a")
    b = repo.add_entry(conn, language="es", native_language="pt-BR", term="b", voice_region="es-MX")
    enrich(conn, a, voice_region_if_unset="es-ES")
    enrich(conn, b, voice_region_if_unset="es-ES")
    assert repo.get_entry(conn, a).voice_region == "es-ES"
    assert repo.get_entry(conn, b).voice_region == "es-MX"


def test_mark_failed_and_set_pending(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    repo.mark_failed(conn, eid, "bad json")
    e = repo.get_entry(conn, eid)
    assert (e.status, e.error_msg) == ("failed", "bad json")
    repo.set_pending(conn, eid)
    e = repo.get_entry(conn, eid)
    assert (e.status, e.error_msg) == ("pending", None)


def test_update_entry_fields(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    repo.update_entry_fields(conn, eid, term="y", meaning_native="  ", voice_region="es-AR")
    e = repo.get_entry(conn, eid)
    assert (e.term, e.meaning_native, e.voice_region) == ("y", None, "es-AR")


def test_update_entry_fields_rejects_unknown_and_blank_term(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    with pytest.raises(ValueError):
        repo.update_entry_fields(conn, eid, status="enriched")
    with pytest.raises(ValueError):
        repo.update_entry_fields(conn, eid, term=" ")


def test_update_example(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola")
    enrich(conn, eid)
    ex = repo.get_entry(conn, eid).examples[0]
    repo.update_example(conn, ex.id, "Nueva.", "Nova.")
    ex2 = repo.get_entry(conn, eid).examples[0]
    assert (ex2.sentence, ex2.translation_native) == ("Nueva.", "Nova.")


def test_set_manual_tags_replaces_only_manual(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", manual_tags=["a"])
    enrich(conn, eid, auto_tags=["verb"])
    repo.set_manual_tags(conn, eid, ["b", "c"])
    assert {(t.name, t.kind) for t in repo.get_entry(conn, eid).tags} == {
        ("b", "manual"), ("c", "manual"), ("verb", "auto")}


def test_delete_entry_cascades(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", manual_tags=["a"])
    enrich(conn, eid)
    repo.delete_entry(conn, eid)
    assert repo.get_entry(conn, eid) is None
    for table in ("examples", "entry_tags", "srs_state"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_native_language_is_stored(conn):
    eid = repo.add_entry(conn, language="it", native_language="en", term="ciao")
    assert repo.get_entry(conn, eid).native_language == "en"
