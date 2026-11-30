"""Application bootstrap."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from immersionvault import paths
from immersionvault.app import APP_NAME, AppController
from immersionvault.single_instance import SingleInstance
from immersionvault.ui.theme import apply_dark_theme, make_app_icon


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    instance = SingleInstance()
    if not instance.try_acquire():
        return 0

    apply_dark_theme(app)
    app.setWindowIcon(make_app_icon())
    base = paths.data_dir()
    base.mkdir(parents=True, exist_ok=True)

    controller = AppController(app, base)
    instance.show_requested.connect(controller.show_main)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
