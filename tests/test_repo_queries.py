from datetime import date, timedelta

from immersionvault.db import repo
from immersionvault.srs.scheduler import SrsState

TODAY = date(2026, 12, 1)


def make(conn, term, *, sentence=None, tags=(), enrich=True, examples=None, meaning="m"):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term=term, context_sentence=sentence, manual_tags=tags)
    if enrich:
        repo.apply_enrichment(
            conn, eid, meaning_native=meaning, grammar_notes="",
            examples=examples or [("Uno.", "Um."), ("Dos.", "Dois.")],
            auto_tags=[], voice_region_if_unset=None, today=TODAY,
        )
    return eid


# ---------- audio ----------

def test_add_get_and_clear_audio(conn):
    eid = make(conn, "hola", sentence="Hola, ¿qué tal?")
    repo.add_audio(conn, eid, "term", None, "normal", "a.mp3")
    repo.add_audio(conn, eid, "term", None, "slow", "b.mp3")
    repo.add_audio(conn, eid, "context", None, "normal", "c.mp3")
    assert len(repo.get_audio(conn, eid)) == 3
    repo.clear_audio(conn, eid, "term", None)
    assert [a.kind for a in repo.get_audio(conn, eid)] == ["context"]
    repo.clear_audio(conn, eid)
    assert repo.get_audio(conn, eid) == []


def test_clear_audio_for_one_example(conn):
    eid = make(conn, "hola")
    ex1, ex2 = repo.get_entry(conn, eid).examples
    repo.add_audio(conn, eid, "example", ex1.id, "normal", "1.mp3")
    repo.add_audio(conn, eid, "example", ex2.id, "normal", "2.mp3")
    repo.clear_audio(conn, eid, "example", ex1.id)
    assert [a.ref_id for a in repo.get_audio(conn, eid)] == [ex2.id]


def test_all_audio_files(conn):
    eid = make(conn, "hola")
    repo.add_audio(conn, eid, "term", None, "normal", "a.mp3")
    repo.add_audio(conn, eid, "term", None, "slow", "b.mp3")
    assert repo.all_audio_files(conn) == {"a.mp3", "b.mp3"}


def test_reenrichment_drops_example_audio(conn):
    eid = make(conn, "hola")
    ex = repo.get_entry(conn, eid).examples[0]
    repo.add_audio(conn, eid, "example", ex.id, "normal", "1.mp3")
    repo.add_audio(conn, eid, "term", None, "normal", "t.mp3")
    repo.apply_enrichment(conn, eid, meaning_native="m", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                          auto_tags=[], voice_region_if_unset=None, today=TODAY)
    assert [a.kind for a in repo.get_audio(conn, eid)] == ["term"]


# ---------- srs ----------

def test_save_and_reset_srs(conn):
    eid = make(conn, "hola")
    later = TODAY + timedelta(days=3)
    repo.save_srs(conn, SrsState(eid, 3, later, box_streak=2, last_reviewed=TODAY))
    s = repo.get_srs(conn, eid)
    assert (s.box, s.due_date, s.box_streak, s.last_reviewed) == (3, later, 2, TODAY)
    repo.reset_srs(conn, eid, TODAY)
    s = repo.get_srs(conn, eid)
    assert (s.box, s.due_date, s.box_streak) == (1, TODAY, 0)


# ---------- search ----------

def test_search_is_accent_and_case_insensitive(conn):
    make(conn, "Canción")
    make(conn, "perro")
    assert [r.term for r in repo.search_entries(conn, text="cancion")] == ["Canción"]


def test_search_matches_meaning_sentence_and_examples(conn):
    make(conn, "a", meaning="cachorro")
    make(conn, "b", sentence="Vamos a la playa")
    make(conn, "c", examples=[("Tengo hambre.", "x"), ("Y.", "y")])
    assert [r.term for r in repo.search_entries(conn, text="cachorro")] == ["a"]
    assert [r.term for r in repo.search_entries(conn, text="playa")] == ["b"]
    assert [r.term for r in repo.search_entries(conn, text="hambre")] == ["c"]


def test_search_box_and_mastered_filters(conn):
    a, b, c = make(conn, "a"), make(conn, "b"), make(conn, "c")
    repo.save_srs(conn, SrsState(b, 3, TODAY, box_streak=0))
    repo.save_srs(conn, SrsState(c, 3, TODAY, box_streak=3))
    assert [r.term for r in repo.search_entries(conn, box="1")] == ["a"]
    assert [r.term for r in repo.search_entries(conn, box="3")] == ["b"]
    mastered = repo.search_entries(conn, box="mastered")
    assert [r.term for r in mastered] == ["c"] and mastered[0].mastered


def test_search_tag_and_status_filters(conn):
    make(conn, "a", tags=["Show"])
    make(conn, "b", enrich=False)
    assert [r.term for r in repo.search_entries(conn, tag="show")] == ["a"]
    pending = repo.search_entries(conn, status="pending")
    assert [r.term for r in pending] == ["b"] and pending[0].box is None


def test_search_orders_newest_first(conn):
    make(conn, "first")
    make(conn, "second")
    assert [r.term for r in repo.search_entries(conn)] == ["second", "first"]


def test_all_tags_only_in_use_and_languages(conn):
    eid = make(conn, "a", tags=["Zeta", "alpha"])
    repo.set_manual_tags(conn, eid, ["alpha"])
    assert repo.all_tags(conn) == ["alpha"]
    assert repo.languages_in_use(conn) == ["es"]


# ---------- work queue ----------

def test_entries_needing_work(conn):
    pending = make(conn, "p", enrich=False)
    no_audio = make(conn, "n", sentence="Hola.")  # needs 2*(1+1+2) = 8 files
    complete = make(conn, "c")                      # needs 2*(1+0+2) = 6 files
    e = repo.get_entry(conn, complete)
    for kind, ref in [("term", None)] + [("example", x.id) for x in e.examples]:
        for speed in ("normal", "slow"):
            repo.add_audio(conn, complete, kind, ref, speed, f"{kind}{ref}{speed}.mp3")
    failed = make(conn, "f", enrich=False)
    repo.mark_failed(conn, failed, "x")
    assert repo.entries_needing_work(conn) == [pending, no_audio]


def _add(conn, term, language="es"):
    return repo.add_entry(conn, language=language, native_language="pt-BR", term=term)


def test_find_same_term_ignores_case_accents_and_spaces(conn):
    eid = _add(conn, "Canción")
    assert [m.id for m in repo.find_same_term(conn, "es", "  cancion ")] == [eid]


def test_find_same_term_other_language_does_not_match(conn):
    _add(conn, "casa", language="it")
    assert repo.find_same_term(conn, "es", "casa") == []


def test_find_same_term_counts_every_status_newest_first(conn):
    first = _add(conn, "onda")
    second = _add(conn, "Onda")
    conn.execute("UPDATE entries SET status = 'failed' WHERE id = ?", (first,))
    conn.execute("UPDATE entries SET created_at = '2026-11-01T10:00:00' WHERE id = ?", (first,))
    conn.execute("UPDATE entries SET created_at = '2026-11-12T10:00:00' WHERE id = ?", (second,))
    matches = repo.find_same_term(conn, "es", "onda")
    assert [m.id for m in matches] == [second, first]
    assert matches[0].created_at == "2026-11-12T10:00:00"


def test_find_same_term_blank_returns_empty(conn):
    _add(conn, "onda")
    assert repo.find_same_term(conn, "es", "   ") == []
