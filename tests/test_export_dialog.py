import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date  # noqa: E402

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from immersionvault.export_service import ExportOptions  # noqa: E402
from immersionvault.ui.export_dialog import ExportDialog, default_filename  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_defaults_then_csv_disables_audio(app):
    d = ExportDialog("it")
    assert d.options() == ExportOptions(fmt="apkg", language="it", include_unenriched=False,
                                        include_audio=True)
    d.csv.setChecked(True)
    assert not d.include_audio.isEnabled()
    d.language.setCurrentIndex(1)
    d.include_unenriched.setChecked(True)
    assert d.options() == ExportOptions(fmt="csv", language=None, include_unenriched=True,
                                        include_audio=False)


def test_default_filename():
    day = date(2026, 11, 30)
    assert default_filename(ExportOptions("apkg", "es"), day) == "ImmersionVault-Spanish-2026-11-30.apkg"
    assert default_filename(ExportOptions("csv", None), day) == "ImmersionVault-All-2026-11-30.csv"
