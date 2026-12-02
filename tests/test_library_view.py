import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


from immersionvault.ui.library_view import LibraryView  # noqa: E402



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


from immersionvault.db import repo  # noqa: E402


def test_show_search_resets_filters_and_lists_matches(app, conn):
    repo.add_entry(conn, language="es", native_language="pt-BR", term="onda")
    repo.add_entry(conn, language="es", native_language="pt-BR", term="casa")
    view = LibraryView(conn, on_open_card=print, on_retry=print, language="es",
                       on_export=lambda: None, on_open_settings=lambda: None)
    view.refresh()
    view.status_filter.setCurrentIndex(view.status_filter.count() - 1)
    view.show_search("onda")
    assert view.search.text() == "onda"
    assert all(c.currentIndex() == 0 for c in view._combos)
    assert view.table.rowCount() == 1
    assert view.table.item(0, 0).text() == "onda"
