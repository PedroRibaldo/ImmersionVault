from datetime import date, timedelta

from immersionvault.db import repo
from immersionvault.srs.scheduler import SrsState
from immersionvault.ui.quiz_view import QuizView

TODAY = date.today()


class FakePlayer:
    def play(self, path):
        pass

    def stop(self):
        pass


def make(conn, term):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term=term)
    repo.apply_enrichment(conn, eid, meaning_native="m", grammar_notes="", examples=[("A.", "a"), ("B.", "b")],
                          auto_tags=[], voice_region_if_unset=None, today=TODAY)
    return eid


def view(conn, tmp_path):
    return QuizView(conn, tmp_path, FakePlayer(), on_progress=lambda: None, language="es")


def grade(v, correct):
    v._reveal()
    v._answer(correct)


def counts(conn):
    return (conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM quiz_days").fetchone()[0])


def test_daily_session_box1_card_needs_two_prompts(app, conn, tmp_path):
    eid = make(conn, "hola")
    v = view(conn, tmp_path)
    v.refresh()
    v._start()
    assert v._session.total_prompts == 2 and v.progress.text().startswith("0 of 2")
    grade(v, True)
    assert repo.get_srs(conn, eid).box_streak == 0          # first prompt alone decides nothing
    grade(v, True)
    assert v._pages.currentIndex() == 2
    s = repo.get_srs(conn, eid)
    assert (s.box, s.box_streak) == (1, 1)
    assert counts(conn) == (2, 1)
    v.close()


def test_practice_writes_nothing(app, conn, tmp_path):
    eid = make(conn, "hola")
    repo.save_srs(conn, SrsState(eid, 3, TODAY + timedelta(days=7)))
    v = view(conn, tmp_path)
    v.refresh()                                               # nothing due: marks today done
    assert not v.start_button.isVisibleTo(v) and v.practice_button.isVisibleTo(v)
    before = counts(conn)
    v._start_practice()
    assert v._session.practice and v.practice_label.isVisibleTo(v)
    grade(v, False)
    grade(v, True)
    assert v._pages.currentIndex() == 2 and v.finish_practice_button.isVisibleTo(v)
    assert counts(conn) == before
    s = repo.get_srs(conn, eid)
    assert (s.box, s.box_streak, s.due_date) == (3, 0, TODAY + timedelta(days=7))
    v.close()


def test_deleted_card_prompts_are_skipped(app, conn, tmp_path):
    eid = make(conn, "hola")
    v = view(conn, tmp_path)
    v.refresh()
    v._start()
    repo.delete_entry(conn, eid)
    grade(v, True)                                            # its second prompt is dropped
    assert v._pages.currentIndex() == 2
    v.close()


def test_empty_vault_hides_practice(app, conn, tmp_path):
    v = view(conn, tmp_path)
    v.refresh()
    assert not v.practice_button.isVisibleTo(v)
    v.close()
