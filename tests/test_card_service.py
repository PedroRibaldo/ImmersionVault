from dataclasses import replace
from datetime import date

from immersionvault import card_service
from immersionvault.card_service import CardEdits, ExampleEdit
from immersionvault.db import repo


def setup_entry(conn, sentence="Hola, Juan."):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", context_sentence=sentence)
    repo.apply_enrichment(conn, eid, meaning_native="olá", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                          auto_tags=[], voice_region_if_unset=None, today=date(2026, 12, 1))
    e = repo.get_entry(conn, eid)
    repo.add_audio(conn, eid, "term", None, "normal", "t.mp3")
    if sentence:
        repo.add_audio(conn, eid, "context", None, "normal", "c.mp3")
    for ex in e.examples:
        repo.add_audio(conn, eid, "example", ex.id, "normal", f"{ex.id}.mp3")
    return eid, e


def unchanged(e):
    return CardEdits(
        term=e.term, context_sentence=e.context_sentence, source=e.source,
        meaning_native=e.meaning_native, grammar_notes=e.grammar_notes, voice_region=e.voice_region,
        manual_tags=[], examples=[ExampleEdit(x.id, x.sentence, x.translation_native) for x in e.examples],
    )


def kinds(conn, eid):
    return sorted((a.kind, a.ref_id or 0) for a in repo.get_audio(conn, eid))


def test_text_only_edit_keeps_audio(conn):
    eid, e = setup_entry(conn)
    before = kinds(conn, eid)
    needs = card_service.save_card(conn, eid, replace(unchanged(e), meaning_native="oi", manual_tags=["x"]))
    assert needs is False
    assert kinds(conn, eid) == before
    e2 = repo.get_entry(conn, eid)
    assert e2.meaning_native == "oi" and [t.name for t in e2.tags] == ["x"]


def test_term_change_clears_only_term_audio(conn):
    eid, e = setup_entry(conn)
    assert card_service.save_card(conn, eid, replace(unchanged(e), term="holi")) is True
    assert ("term", 0) not in kinds(conn, eid)
    assert ("context", 0) in kinds(conn, eid)


def test_example_change_clears_that_example_audio(conn):
    eid, e = setup_entry(conn)
    ex1, ex2 = e.examples
    edits = replace(unchanged(e), examples=[ExampleEdit(ex1.id, "Nuevo.", "Novo."),
                                            ExampleEdit(ex2.id, ex2.sentence, "outra")])
    assert card_service.save_card(conn, eid, edits) is True
    remaining = kinds(conn, eid)
    assert ("example", ex1.id) not in remaining and ("example", ex2.id) in remaining
    assert repo.get_entry(conn, eid).examples[0].sentence == "Nuevo."


def test_accent_change_clears_all_audio(conn):
    eid, e = setup_entry(conn)
    assert card_service.save_card(conn, eid, replace(unchanged(e), voice_region="es-AR")) is True
    assert repo.get_audio(conn, eid) == []
    assert repo.get_entry(conn, eid).voice_region == "es-AR"


def test_adding_sentence_triggers_reenrichment(conn):
    eid, e = setup_entry(conn, sentence=None)
    needs = card_service.save_card(conn, eid, replace(unchanged(e), context_sentence="¡Hola!"))
    assert needs is True
    assert repo.get_entry(conn, eid).status == "pending"


def test_editing_existing_sentence_does_not_reenrich(conn):
    eid, e = setup_entry(conn)
    card_service.save_card(conn, eid, replace(unchanged(e), context_sentence="Hola, Ana."))
    assert repo.get_entry(conn, eid).status == "enriched"
    assert ("context", 0) not in kinds(conn, eid)


def test_reenrich_in_switches_native_language_and_queues(conn):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola")
    repo.apply_enrichment(conn, eid, meaning_native="olá", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                          auto_tags=[], voice_region_if_unset=None, today=date(2026, 12, 1))
    card_service.reenrich_in(conn, eid, "en")
    e = repo.get_entry(conn, eid)
    assert (e.native_language, e.status) == ("en", "pending")
    assert e.meaning_native == "olá"  # kept until Gemini replaces it
