"""Wires settings, DB, worker thread, hotkey, tray and windows together."""
from __future__ import annotations

import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QLocale, QObject, QThread, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon,
)

from immersionvault import config, export_service, paths
from immersionvault.audio import AudioPlayer
from immersionvault.config import Settings
from immersionvault.db import repo, schema
from immersionvault.enrichment.worker import EnrichmentWorker
from immersionvault.hotkey import GlobalHotkey, HotkeyError, parse_hotkey, validate_open_existing_key
from immersionvault.languages import resolve_region, target_name, valid_pair
from immersionvault.ui.capture_window import CaptureData, CaptureWindow
from immersionvault.ui.dashboard_view import DashboardView
from immersionvault.ui.export_dialog import ExportDialog, default_filename
from immersionvault.ui.card_detail import CardDetailDialog
from immersionvault.ui.library_view import LibraryView
from immersionvault.ui.main_window import MainWindow
from immersionvault.ui.quiz_view import QuizView
from immersionvault.ui.settings_view import SettingsView
from immersionvault.ui.setup_wizard import SetupWizard, default_target, guess_native
from immersionvault.ui.theme import make_app_icon

APP_NAME = "ImmersionVault"


class AppController(QObject):
    wake_worker = Signal()
    settings_changed = Signal(object)
    activeLanguageChanged = Signal(str)

    def __init__(self, app: QApplication, base_dir: Path):
        super().__init__()
        self._app = app
        self._base = base_dir
        self._settings_file = paths.settings_path(base_dir)
        self._audio_dir = paths.audio_dir(base_dir)
        self._audio_dir.mkdir(parents=True, exist_ok=True)
        self._first_run = not self._settings_file.exists()
        self._settings = config.load_settings(self._settings_file)
        self._conn = schema.connect(paths.db_path(base_dir))
        self._player = AudioPlayer(self)
        self._key_warning_shown = False

        language = self._settings.target_language
        self.library = LibraryView(self._conn, on_open_card=self.open_card, on_retry=self._retry_entry,
                                   language=language, on_export=self._export,
                                   on_open_settings=self._open_settings)
        self.settings_view = SettingsView(self._settings, on_save=self._apply_settings, data_dir=base_dir,
                                          on_run_setup=self.run_setup)
        self.dashboard = DashboardView(self._conn, language=language)
        self.quiz = QuizView(self._conn, self._audio_dir, self._player, on_progress=self._on_quiz_progress,
                             language=language)
        self.window = MainWindow([
            ("quiz", "Quiz", self.quiz),
            ("library", "Library", self.library),
            ("dashboard", "Dashboard", self.dashboard),
            ("settings", "Settings", self.settings_view),
        ])
        self.window.page_changed.connect(self._on_page_changed)
        self.window.set_language(self._settings.target_language)
        self.window.language_changed.connect(self._on_language_changed)
        self._capture_language = self._settings.target_language
        self.capture = CaptureWindow(
            on_save=self._save_capture, find_duplicates=self._find_duplicates,
            on_open_existing=self._open_existing,
            open_existing_key=self._settings.open_existing_key,
        )
        self._show_hotkey_hints()

        self._setup_tray()
        self._setup_worker()
        self._hotkey = GlobalHotkey(app)
        self._hotkey.triggered.connect(self.open_capture)
        try:
            self._hotkey.register(self._settings.hotkey)
        except (HotkeyError, ValueError) as exc:
            self._notify(f"Capture hotkey not active: {exc}", warning=True)

    # ---------- lifecycle ----------

    def start(self) -> None:
        if getattr(sys, "frozen", False) and paths.is_inside_onedrive(self._base):
            QMessageBox.warning(
                self.window, APP_NAME,
                f"ImmersionVault's data folder is inside OneDrive:\n{self._base}\n\n"
                "OneDrive syncing can corrupt vocab.db. Move ImmersionVault.exe and its "
                "data out of OneDrive (for example to C:\\ImmersionVault).",
            )
        self.library.refresh()
        self._update_key_banner()
        self.show_main()
        if self._first_run:
            self.run_setup(first_run=True)

    def show_main(self) -> None:
        self._refresh_due()  # the day may have changed while the window was hidden
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def quit(self) -> None:
        self._hotkey.unregister()
        self._thread.quit()
        if not self._thread.wait(5000):
            self._thread.terminate()
            self._thread.wait(1000)
        self.tray.hide()
        self._app.quit()

    # ---------- tray & worker ----------

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        self._tray_menu = QMenu()
        self._tray_menu.addAction("Open ImmersionVault").triggered.connect(self.show_main)
        self._tray_menu.addAction("Capture…").triggered.connect(self.open_capture)
        self._tray_menu.addSeparator()
        self._tray_menu.addAction("Quit").triggered.connect(self.quit)
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_main()

    def _notify(self, text: str, warning: bool = False) -> None:
        icon = (QSystemTrayIcon.MessageIcon.Warning if warning
                else QSystemTrayIcon.MessageIcon.Information)
        self.tray.showMessage(APP_NAME, text, icon, 4000)

    def _setup_worker(self) -> None:
        self._thread = QThread(self)
        self._worker = EnrichmentWorker(paths.db_path(self._base), self._audio_dir, self._settings)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.start)
        self.wake_worker.connect(self._worker.wake)
        self.settings_changed.connect(self._worker.update_settings)
        # Bound methods of this main-thread QObject => queued connections (never lambdas here:
        # a lambda would run on the worker thread and touch widgets from it).
        self._worker.entry_changed.connect(self._on_entry_changed)
        self._worker.entry_enriched.connect(self._on_entry_enriched)
        self._worker.needs_api_key.connect(self._on_needs_key)
        self._thread.start()

    @Slot(int)
    def _on_entry_changed(self, _entry_id: int) -> None:
        self.library.schedule_refresh()
        self._refresh_due()
        self._refresh_dashboard_if_visible()

    # ---------- quiz ----------

    def _refresh_due(self) -> None:
        due = repo.count_due(self._conn, date.today(), language=self._settings.target_language)
        self.window.set_nav_label("quiz", f"Quiz ({due})" if due else "Quiz")
        self.quiz.refresh()  # no-op while a session is running
        self._refresh_dashboard_if_visible()

    def _refresh_dashboard_if_visible(self) -> None:
        if self.window.isVisible() and self.window.current_page() == "dashboard":
            self.dashboard.refresh()

    def _on_quiz_progress(self) -> None:
        self.library.schedule_refresh()
        due = repo.count_due(self._conn, date.today(), language=self._settings.target_language)
        self.window.set_nav_label("quiz", f"Quiz ({due})" if due else "Quiz")

    def _on_page_changed(self, key: str) -> None:
        if key == "quiz":
            self.quiz.setFocus()
        elif key == "dashboard":
            self.dashboard.refresh()

    @Slot(int, str)
    def _on_entry_enriched(self, _entry_id: int, term: str) -> None:
        self._notify(f"✓ {term} saved")

    @Slot()
    def _on_needs_key(self) -> None:
        if not self._key_warning_shown:
            self._key_warning_shown = True
            self._notify("Add your Gemini API key in Settings to enrich captured words.", warning=True)

    # ---------- capture ----------

    def open_capture(self) -> None:
        language = self._settings.target_language
        self._capture_language = language
        region_pref, _gender = self._settings.voice_pref(language)
        self.capture.open(
            QGuiApplication.clipboard().text(),
            language, resolve_region(language, region_pref),
        )

    def _save_capture(self, data: CaptureData) -> None:
        repo.add_entry(
            self._conn, language=self._settings.target_language,
            native_language=self._settings.native_language, term=data.term,
            context_sentence=data.sentence, source=data.source,
            voice_region=data.voice_region, manual_tags=data.tags,
        )
        self.library.refresh()
        self._refresh_due()
        self.wake_worker.emit()

    def _find_duplicates(self, term: str) -> list[repo.TermMatch]:
        return repo.find_same_term(self._conn, self._capture_language, term)

    def _open_existing(self, term: str) -> None:
        matches = self._find_duplicates(term)  # a card may have been deleted meanwhile
        if len(matches) == 1:
            self.show_main()
            self.open_card(matches[0].id)
            return
        self.window.show_page("library")
        self.library.show_search(term)
        self.show_main()

    # ---------- library / cards ----------

    def open_card(self, entry_id: int) -> None:
        if repo.get_entry(self._conn, entry_id) is None:
            return
        dialog = CardDetailDialog(self._conn, entry_id, self._audio_dir, self._player,
                                  on_changed=self._on_card_changed,
                                  current_native=self._settings.native_language, parent=self.window)
        dialog.exec()

    def _on_card_changed(self, needs_worker: bool) -> None:
        self.library.refresh()
        self._refresh_due()
        if needs_worker:
            self.wake_worker.emit()

    def _export(self) -> None:
        dialog = ExportDialog(self._settings.target_language, parent=self.window)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        options = dialog.options()
        rows = repo.export_rows(self._conn, language=options.language,
                                include_unenriched=options.include_unenriched)
        if not rows:
            QMessageBox.information(self.window, APP_NAME,
                                    "Nothing to export: no cards match these options.")
            return
        downloads = Path.home() / "Downloads"
        start = (downloads if downloads.is_dir() else Path.home()) / default_filename(
            options, date.today())
        file_filter = "Anki deck (*.apkg)" if options.fmt == "apkg" else "CSV file (*.csv)"
        chosen, _ = QFileDialog.getSaveFileName(self.window, "Export cards", str(start), file_filter)
        if not chosen:
            return
        target = Path(chosen)
        try:
            if options.fmt == "apkg":
                count = export_service.export_apkg(rows, target, self._audio_dir,
                                                   options.include_audio)
            else:
                count = export_service.export_csv(rows, target)
        except OSError as exc:
            QMessageBox.warning(self.window, APP_NAME, f"Export failed: {exc}")
            return
        self._notify(f"Exported {count} card{'s' if count != 1 else ''} to {target.name}")

    def _retry_entry(self, entry_id: int) -> None:
        repo.set_pending(self._conn, entry_id)
        self.library.refresh()
        self.wake_worker.emit()

    # ---------- settings ----------

    def _store_settings(self, new: Settings) -> None:
        self._settings = new
        config.save_settings(self._settings_file, new)
        self.settings_changed.emit(new)
        self._show_hotkey_hints()
        self._update_key_banner()

    def _update_key_banner(self) -> None:
        self.library.set_key_missing(not self._settings.gemini_api_key)

    def _open_settings(self) -> None:
        self.window.show_page("settings")
        self.show_main()

    def _show_hotkey_hints(self) -> None:
        hotkey = self._settings.hotkey
        self.window.set_capture_hotkey(hotkey)
        self.library.set_capture_hotkey(hotkey)
        self.quiz.set_capture_hotkey(hotkey)

    @Slot(str)
    def _on_language_changed(self, code: str) -> None:
        if code == self._settings.target_language:
            return
        if not valid_pair(self._settings.native_language, code):
            self.window.set_language(self._settings.target_language)
            self._notify(f"You can't study {target_name(code)} with {target_name(code)} as "
                         "your language. Change 'Your language' in Settings first.", warning=True)
            return
        self._store_settings(replace(self._settings, target_language=code))
        self._sync_language()
        self.activeLanguageChanged.emit(code)

    def _sync_language(self) -> None:
        code = self._settings.target_language
        self.window.set_language(code)
        for view in (self.library, self.quiz, self.dashboard, self.settings_view):
            view.set_language(code)
        self._refresh_due()
        self._refresh_dashboard_if_visible()

    def run_setup(self, first_run: bool = False) -> None:
        start = self._settings
        if first_run:
            native = guess_native(QLocale.system().name())
            start = replace(start, native_language=native, target_language=default_target(native))
        wizard = SetupWizard(start, parent=self.window)
        wizard.exec()  # Cancel keeps whatever was chosen so far; settings.json is still written
        new = wizard.result_settings()
        error = self._apply_settings(new)
        if error:  # usually the hotkey is taken by another program
            self._apply_settings(replace(new, hotkey=self._settings.hotkey))
            self._notify(f"Capture hotkey not changed: {error}", warning=True)
        self.settings_view.load(self._settings)
        self._sync_language()
        if first_run:
            self._notify(f"Press {self._settings.hotkey} while watching anything to "
                         "capture a word.")

    def _apply_settings(self, new: Settings) -> str | None:
        if not valid_pair(new.native_language, new.target_language):
            return "Your language and the language you're learning must be different."
        try:
            parse_hotkey(new.hotkey)
        except ValueError as exc:
            return f"Hotkey: {exc}"
        key_error = validate_open_existing_key(new.open_existing_key, new.hotkey)
        if key_error:
            return f"Open existing card: {key_error}"
        if new.hotkey != self._settings.hotkey:
            try:
                self._hotkey.register(new.hotkey)
            except HotkeyError as exc:
                try:
                    self._hotkey.register(self._settings.hotkey)
                except (HotkeyError, ValueError):
                    pass
                return str(exc)
        self._store_settings(new)
        self.capture.set_open_existing_key(new.open_existing_key)
        self._key_warning_shown = False
        self.wake_worker.emit()
        return None
