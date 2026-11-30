"""Editable card with per-sentence audio playback."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Callable

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from immersionvault import card_service
from immersionvault.audio import AudioPlayer
from immersionvault.card_service import CardEdits, ExampleEdit
from immersionvault.db import repo
from immersionvault.languages import regions
from immersionvault.srs.scheduler import is_mastered
from immersionvault.text_utils import parse_tags
from immersionvault.ui.library_view import BOX_LABELS


class CardDetailDialog(QDialog):
    def __init__(self, conn: sqlite3.Connection, entry_id: int, audio_dir: Path,
                 player: AudioPlayer, on_changed: Callable[[bool], None], parent=None):
        super().__init__(parent)
        self._conn = conn
        self._entry_id = entry_id
        self._player = player
        self._on_changed = on_changed
        entry = repo.get_entry(conn, entry_id)
        self.setWindowTitle(f"Card: {entry.term}")
        self.resize(680, 720)
        audio = {(a.kind, a.ref_id, a.speed): audio_dir / a.file_path
                 for a in repo.get_audio(conn, entry_id)}

        form = QFormLayout()
        self.term = QLineEdit(entry.term)
        form.addRow("Term", self._with_audio(self.term, audio, "term", None))
        self.sentence = QLineEdit(entry.context_sentence or "")
        form.addRow("Sentence", self._with_audio(self.sentence, audio, "context", None))
        self.source = QLineEdit(entry.source or "")
        form.addRow("Source", self.source)
        self.meaning = QPlainTextEdit(entry.meaning_pt or "")
        self.meaning.setFixedHeight(64)
        form.addRow("Meaning (pt-BR)", self.meaning)
        self.notes = QPlainTextEdit(entry.grammar_notes or "")
        self.notes.setFixedHeight(64)
        form.addRow("Grammar notes", self.notes)

        self._examples: list[tuple[int, QLineEdit, QLineEdit]] = []
        for ex in entry.examples:
            sentence = QLineEdit(ex.sentence)
            translation = QLineEdit(ex.translation_pt)
            form.addRow(f"Example {ex.position}", self._with_audio(sentence, audio, "example", ex.id))
            form.addRow("", translation)
            self._examples.append((ex.id, sentence, translation))

        self.tags = QLineEdit(", ".join(t.name for t in entry.tags if t.kind == "manual"))
        form.addRow("My tags", self.tags)
        auto = ", ".join(t.name for t in entry.tags if t.kind == "auto") or "—"
        form.addRow("Auto tags", QLabel(auto))

        self.accent = QComboBox()
        self.accent.addItem("Default accent", None)
        for code, label in regions(entry.language):
            self.accent.addItem(label, code)
        index = self.accent.findData(entry.voice_region) if entry.voice_region else 0
        self.accent.setCurrentIndex(max(index, 0))
        form.addRow("Accent", self.accent)

        status = entry.status + (f": {entry.error_msg}" if entry.error_msg else "")
        form.addRow("Status", QLabel(status))
        srs = repo.get_srs(conn, entry_id)
        if srs is None:
            srs_text = "not scheduled yet"
        elif is_mastered(srs):
            srs_text = f"★ mastered · next review {srs.due_date.isoformat()}"
        else:
            srs_text = f"Box {BOX_LABELS[srs.box]} · next review {srs.due_date.isoformat()}"
        form.addRow("Review", QLabel(srs_text))

        body = QWidget()
        body.setLayout(form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)

        buttons = QHBoxLayout()
        for text, slot in (("Delete", self._delete), ("Reset to Box 1", self._reset),
                           ("Re-enrich", self._reenrich)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(close)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addLayout(buttons)

    def _with_audio(self, edit: QLineEdit, audio: dict, kind: str, ref_id: int | None) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(edit, 1)
        for speed, label, tip in (("normal", "▶", "Play"), ("slow", "🐢", "Play slowly")):
            path = audio.get((kind, ref_id, speed))
            button = QToolButton(text=label)
            available = path is not None and path.exists()
            button.setEnabled(available)
            button.setToolTip(tip if available else "Audio not generated yet")
            button.clicked.connect(lambda _checked=False, p=path: self._player.play(p))
            h.addWidget(button)
        return row

    def _save(self) -> None:
        term = self.term.text().strip()
        if not term:
            QMessageBox.warning(self, "ImmersionVault", "The term cannot be empty.")
            return
        edits = CardEdits(
            term=term,
            context_sentence=self.sentence.text().strip() or None,
            source=self.source.text().strip() or None,
            meaning_pt=self.meaning.toPlainText().strip() or None,
            grammar_notes=self.notes.toPlainText().strip() or None,
            voice_region=self.accent.currentData(),
            manual_tags=parse_tags(self.tags.text()),
            examples=[ExampleEdit(ex_id, s.text().strip(), t.text().strip())
                      for ex_id, s, t in self._examples],
        )
        needs_worker = card_service.save_card(self._conn, self._entry_id, edits)
        self._on_changed(needs_worker)
        self.accept()

    def _reenrich(self) -> None:
        repo.set_pending(self._conn, self._entry_id)
        self._on_changed(True)
        self.accept()

    def _reset(self) -> None:
        repo.reset_srs(self._conn, self._entry_id, date.today())
        self._on_changed(False)
        self.accept()

    def _delete(self) -> None:
        answer = QMessageBox.question(self, "ImmersionVault", "Delete this card permanently?")
        if answer == QMessageBox.StandardButton.Yes:
            repo.delete_entry(self._conn, self._entry_id)
            self._on_changed(False)
            self.accept()
