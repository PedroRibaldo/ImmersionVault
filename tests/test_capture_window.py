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
