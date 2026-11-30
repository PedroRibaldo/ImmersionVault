import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QWidget  # noqa: E402

from immersionvault.ui.main_window import MainWindow  # noqa: E402



def test_language_combo_lists_targets_and_emits(app):
    w = MainWindow([("quiz", "Quiz", QWidget())])
    assert [w.language_combo.itemData(i) for i in range(w.language_combo.count())] == ["es", "en", "it"]
    seen = []
    w.language_changed.connect(seen.append)
    w.language_combo.setCurrentIndex(2)
    assert seen == ["it"]


def test_set_language_does_not_emit(app):
    w = MainWindow([("quiz", "Quiz", QWidget())])
    seen = []
    w.language_changed.connect(seen.append)
    w.set_language("en")
    assert w.language_combo.currentData() == "en" and seen == []
