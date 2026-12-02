from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtTest import QTest

from immersionvault.ui.capture_window import CaptureWindow


def test_capture_opens_blank_except_clipboard_sentence(app):
    saved = []
    w = CaptureWindow(on_save=saved.append)
    w.open("¿Qué onda?", "es", "es-MX")
    assert w.sentence.text() == "¿Qué onda?"
    w.term.setText("onda")
    w.source.setText("Narcos S1E1")
    w.tags.setText("slang")
    w.accent.setCurrentIndex(1)
    w._save()
    assert saved[0].source == "Narcos S1E1"

    w.open("", "es", "es-MX")
    assert (w.term.text(), w.sentence.text(), w.source.text(), w.tags.text()) == ("", "", "", "")
    assert w.accent.currentIndex() == 0 and w.accent.currentData() is None
    w.close()


class _RecordingHandle:
    def __init__(self):
        self.moves = 0

    def startSystemMove(self):
        self.moves += 1
        return True


def _shown_window(monkeypatch):
    w = CaptureWindow(on_save=lambda data: None)
    w.open("", "es", "es-MX")
    stub = _RecordingHandle()
    monkeypatch.setattr(w, "windowHandle", lambda: stub)
    return w, stub


def test_drag_handle_shows_move_cursor(app):
    w = CaptureWindow(on_save=lambda data: None)
    assert w.drag_handle.cursor().shape() == Qt.CursorShape.SizeAllCursor
    assert w.title.parent() is w.drag_handle
    w.close()


def test_left_press_on_handle_starts_system_move(app, monkeypatch):
    w, stub = _shown_window(monkeypatch)
    QTest.mousePress(w.drag_handle, Qt.MouseButton.LeftButton)
    assert stub.moves == 1
    w.close()


def test_right_press_on_handle_does_not_move(app, monkeypatch):
    w, stub = _shown_window(monkeypatch)
    QTest.mousePress(w.drag_handle, Qt.MouseButton.RightButton)
    assert stub.moves == 0
    w.close()


def test_press_without_window_handle_is_ignored(app, monkeypatch):
    w = CaptureWindow(on_save=lambda data: None)
    w.open("", "es", "es-MX")
    monkeypatch.setattr(w, "windowHandle", lambda: None)
    QTest.mousePress(w.drag_handle, Qt.MouseButton.LeftButton)  # must not raise
    w.close()


def test_reopen_recenters_after_move(app):
    w = CaptureWindow(on_save=lambda data: None)
    w.open("", "es", "es-MX")
    w.move(0, 0)
    w.hide()
    w.open("", "es", "es-MX")
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    assert w.pos() == screen.availableGeometry().center() - w.rect().center()
    w.close()


from immersionvault.db.repo import TermMatch  # noqa: E402
from immersionvault.ui.capture_window import duplicate_message  # noqa: E402


def test_duplicate_message_wording():
    one = [TermMatch(1, "2026-11-12T09:00:00")]
    many = [TermMatch(3, "2026-11-12T09:00:00"), TermMatch(2, "2026-10-01T09:00:00"),
            TermMatch(1, "2026-09-01T09:00:00")]
    assert duplicate_message(one) == "You already have this card (saved 12 Nov 2026)."
    assert duplicate_message(many) == "You already have 3 cards for this word (latest saved 12 Nov 2026)."


def _dup_window(matches):
    saved, opened, checked = [], [], []

    def find(term):
        checked.append(term)
        return matches

    w = CaptureWindow(on_save=saved.append, find_duplicates=find, on_open_existing=opened.append)
    w.open("", "es", "es-MX")
    return w, saved, opened, checked


def test_no_match_saves_on_first_enter(app):
    w, saved, opened, checked = _dup_window([])
    w.term.setText("onda")
    w._save()
    assert checked == ["onda"] and len(saved) == 1 and not w.isVisible()
    w.close()


def test_match_warns_then_second_enter_saves(app):
    w, saved, opened, checked = _dup_window([TermMatch(1, "2026-11-12T09:00:00")])
    w.term.setText("onda")
    w._save()
    assert saved == [] and w.isVisible()
    assert w.duplicate_warning.isVisibleTo(w)
    assert w.duplicate_text.text() == "You already have this card (saved 12 Nov 2026)."
    assert w._open_shortcut.isEnabled()
    w._save()
    assert len(saved) == 1 and len(checked) == 1
    w.close()


def test_editing_term_clears_warning_and_rechecks(app):
    w, saved, opened, checked = _dup_window([TermMatch(1, "2026-11-12T09:00:00")])
    w.term.setText("onda")
    w._save()
    QTest.keyClick(w.term, Qt.Key.Key_S)  # textEdited fires only on user edits
    assert not w.duplicate_warning.isVisibleTo(w)
    assert not w._open_shortcut.isEnabled()
    w._save()
    assert saved == [] and len(checked) == 2
    w.close()


def test_editing_other_fields_keeps_warning(app):
    w, saved, opened, checked = _dup_window([TermMatch(1, "2026-11-12T09:00:00")])
    w.term.setText("onda")
    w._save()
    QTest.keyClick(w.sentence, Qt.Key.Key_A)
    assert w.duplicate_warning.isVisibleTo(w)
    w._save()
    assert len(saved) == 1
    w.close()


def test_open_existing_discards_draft(app):
    w, saved, opened, checked = _dup_window([TermMatch(1, "2026-11-12T09:00:00")])
    w.term.setText(" onda ")
    w._save()
    w._open_existing()
    assert opened == ["onda"] and saved == [] and not w.isVisible()
    w.close()


def test_open_existing_without_warning_does_nothing(app):
    w, saved, opened, checked = _dup_window([])
    w.term.setText("onda")
    w._open_existing()
    assert opened == [] and w.isVisible()
    w.close()


def test_reopen_resets_warning(app):
    w, saved, opened, checked = _dup_window([TermMatch(1, "2026-11-12T09:00:00")])
    w.term.setText("onda")
    w._save()
    w.open("", "es", "es-MX")
    assert not w.duplicate_warning.isVisibleTo(w) and not w._open_shortcut.isEnabled()
    w.close()


def test_set_open_existing_key_rebinds_and_updates_legend(app):
    w, *_ = _dup_window([])
    assert w._open_shortcut.key().toString() == "Ctrl+O"
    w.set_open_existing_key("Alt+E")
    assert w._open_shortcut.key().toString() == "Alt+E"
    assert "Alt+E" in w.duplicate_legend.text() and "Ctrl+O" not in w.duplicate_legend.text()
    w.close()
