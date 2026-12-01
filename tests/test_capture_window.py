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
