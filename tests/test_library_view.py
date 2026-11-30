import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from immersionvault.ui.library_view import LibraryView  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_key_banner_shows_and_opens_settings(app, conn):
    opened = []
    view = LibraryView(conn, on_open_card=print, on_retry=print, language="es",
                       on_export=lambda: None, on_open_settings=lambda: opened.append(True))
    assert not view.key_banner.isVisibleTo(view)
    view.set_key_missing(True)
    assert view.key_banner.isVisibleTo(view)
    view.add_key_button.click()
    assert opened == [True]
    view.set_key_missing(False)
    assert not view.key_banner.isVisibleTo(view)
