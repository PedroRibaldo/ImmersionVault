import gc
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from immersionvault.db import schema  # noqa: E402

# One QApplication for the whole run. Widgets built in tests can be kept alive by reference
# cycles (signal -> lambda -> self); if they were only collected at interpreter exit, after
# PySide tore the application down, Qt crashed and the run exited non-zero although every
# test passed. So at session end every widget is deleted while the application still exists.


@pytest.fixture
def conn():
    c = schema.connect(":memory:")
    yield c
    c.close()


@pytest.fixture(scope="session")
def app():
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    qt_app = QApplication.instance() or QApplication([])
    yield qt_app
    for widget in QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
