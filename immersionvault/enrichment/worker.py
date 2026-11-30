"""Runs the enrichment queue on a background QThread with its own SQLite connection."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from immersionvault.config import Settings
from immersionvault.db import repo, schema
from immersionvault.enrichment import tts
from immersionvault.enrichment.queue import (
    Outcome, fill_missing_audio, next_delay_seconds, process_entry,
)


class EnrichmentWorker(QObject):
    entry_changed = Signal(int)
    entry_enriched = Signal(int, str)
    needs_api_key = Signal()

    def __init__(self, db_file: Path, audio_dir: Path, settings: Settings):
        super().__init__()
        self._db_file = db_file
        self._audio_dir = audio_dir
        self._settings = settings
        self._conn = None
        self._timer: QTimer | None = None
        self._attempt = 0

    @Slot()
    def start(self) -> None:
        self._conn = schema.connect(self._db_file)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.run_pass)
        self.run_pass()

    @Slot(object)
    def update_settings(self, settings: Settings) -> None:
        self._settings = settings

    @Slot()
    def wake(self) -> None:
        if self._timer is None:
            return
        self._timer.stop()
        self._attempt = 0
        self.run_pass()

    @Slot()
    def run_pass(self) -> None:
        retry = False
        gemini_down = False
        for entry_id in repo.entries_needing_work(self._conn):
            if gemini_down:
                # Don't hammer Gemini again this pass, but audio (edge-tts) can still be made.
                fill_missing_audio(self._conn, entry_id, self._settings, self._audio_dir)
                self.entry_changed.emit(entry_id)
                continue
            before = repo.get_entry(self._conn, entry_id)
            was_pending = before is not None and before.status == "pending"
            outcome = process_entry(self._conn, entry_id, self._settings, self._audio_dir)
            after = repo.get_entry(self._conn, entry_id)
            self.entry_changed.emit(entry_id)
            if outcome is Outcome.NEEDS_KEY:
                self.needs_api_key.emit()
                break
            if was_pending and after is not None and after.status == "enriched":
                self.entry_enriched.emit(entry_id, after.term)
            if outcome is Outcome.RETRY_LATER:
                retry = True
                if after is not None and after.status == "pending":
                    gemini_down = True
        tts.cleanup_orphans(self._audio_dir, repo.all_audio_files(self._conn))
        if retry:
            self._timer.start(next_delay_seconds(self._attempt) * 1000)
            self._attempt += 1
        else:
            self._attempt = 0
