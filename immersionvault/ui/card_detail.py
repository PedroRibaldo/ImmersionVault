"""Editable card with per-sentence audio playback."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from immersionvault import card_service
from immersionvault.audio import AudioPlayer
from immersionvault.card_service import CardEdits, ExampleEdit
from immersionvault.db import repo
from immersionvault.languages import native_name, regions
from immersionvault.srs.scheduler import is_mastered
from immersionvault.text_utils import parse_tags
from immersionvault.ui.library_view import BOX_LABELS, added_text
from immersionvault.ui.theme import (
    ERROR, TEXT, WARNING, Glyph, form_label, glyph_html, glyph_icon, label, make_form,
    section_title,
)


def review_text(srs) -> str:
    if srs is None:
        return "Not scheduled yet · it joins the quiz once it's enriched"
    when = added_text(srs.due_date.isoformat())
    if is_mastered(srs):
        return f"★ Mastered · next check {when}"
    return f"Reviewed {BOX_LABELS[srs.box].lower()} · next review {when}"




class CardDetailDialog(QDialog):
    def __init__(self, conn: sqlite3.Connection, entry_id: int, audio_dir: Path,
                 player: AudioPlayer, on_changed: Callable[[bool], None], *,
                 current_native: str, parent=None):
        super().__init__(parent)
        self._conn = conn
        self._entry_id = entry_id
        self._player = player
        self._on_changed = on_changed
        self._current_native = current_native
        self._dirty = False
        entry = repo.get_entry(conn, entry_id)
        self.setWindowTitle(f"Card: {entry.term}")
        self.resize(700, 760)
        audio = {(a.kind, a.ref_id, a.speed): audio_dir / a.file_path
                 for a in repo.get_audio(conn, entry_id)}

        body = QWidget()
        content = QVBoxLayout(body)
        content.setContentsMargins(24, 20, 24, 20)
        content.setSpacing(10)

        # ---- header: term + audio, review summary, status banner ----
        self.term = QLineEdit(entry.term)
        self.term.setObjectName("termInput")
        self.term.setAccessibleName("Term")
        content.addWidget(self._with_audio(self.term, audio, "term", None))
        content.addWidget(label(review_text(repo.get_srs(conn, entry_id)), "hint"))
        banner = self._status_banner(entry.status, entry.error_msg)
        if banner is not None:
            content.addWidget(banner)

        # ---- where it came from ----
        content.addSpacing(8)
        content.addWidget(section_title("Where you found it"))
        form = make_form()
        self.sentence = QLineEdit(entry.context_sentence or "")
        form.addRow(form_label("Sentence"), self._with_audio(self.sentence, audio, "context", None))
        self.source = QLineEdit(entry.source or "")
        self.source.setPlaceholderText("e.g. show + episode")
        form.addRow(form_label("Source"), self.source)
        content.addLayout(form)

        # ---- meaning ----
        content.addSpacing(8)
        content.addWidget(section_title("Meaning"))
        form = make_form()
        self.meaning = QPlainTextEdit(entry.meaning_native or "")
        self.meaning.setFixedHeight(60)
        form.addRow(form_label(native_name(entry.native_language)), self.meaning)
        self.notes = QPlainTextEdit(entry.grammar_notes or "")
        self.notes.setFixedHeight(60)
        form.addRow(form_label("Grammar notes"), self.notes)
        content.addLayout(form)

        # ---- examples ----
        self._examples: list[tuple[int, QLineEdit, QLineEdit]] = []
        if entry.examples:
            content.addSpacing(8)
            content.addWidget(section_title("Examples"))
            form = make_form()
            for ex in entry.examples:
                sentence = QLineEdit(ex.sentence)
                translation = QLineEdit(ex.translation_native)
                translation.setPlaceholderText("Translation")
                pair = QWidget()
                pair_layout = QVBoxLayout(pair)
                pair_layout.setContentsMargins(0, 0, 0, 4)
                pair_layout.setSpacing(4)
                pair_layout.addWidget(self._with_audio(sentence, audio, "example", ex.id))
                pair_layout.addWidget(translation)
                form.addRow(form_label(str(ex.position)), pair)
                self._examples.append((ex.id, sentence, translation))
            content.addLayout(form)

        # ---- organize ----
        content.addSpacing(8)
        content.addWidget(section_title("Organize"))
        form = make_form()
        self.tags = QLineEdit(", ".join(t.name for t in entry.tags if t.kind == "manual"))
        self.tags.setPlaceholderText("Comma-separated, e.g. series, slang")
        form.addRow(form_label("My tags"), self.tags)
        auto = ", ".join(t.name for t in entry.tags if t.kind == "auto") or "—"
        auto_label = label(auto, "hint")
        auto_label.setContentsMargins(0, 8, 0, 0)
        form.addRow(form_label("Auto tags"), auto_label)
        self.accent = QComboBox()
        self.accent.addItem("Default accent", None)
        for code, region in regions(entry.language):
            self.accent.addItem(region, code)
        index = self.accent.findData(entry.voice_region) if entry.voice_region else 0
        self.accent.setCurrentIndex(max(index, 0))
        form.addRow(form_label("Voice accent"), self.accent)
        content.addLayout(form)
        content.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)

        # ---- footer: destructive left, secondary middle, primary right ----
        delete = QPushButton("Delete")
        delete.setObjectName("danger")
        delete.setIcon(glyph_icon(Glyph.DELETE, ERROR, size=16))
        delete.clicked.connect(self._delete)
        reset = QPushButton("Reset progress")
        reset.setToolTip("Move this card back to daily review")
        reset.clicked.connect(self._reset)
        reenrich = QPushButton("Re-enrich")
        reenrich.setToolTip("Ask Gemini again for meaning, notes and examples")
        reenrich.clicked.connect(self._reenrich)
        switch_native = None
        if entry.native_language != current_native:
            switch_native = QPushButton(f"Re-enrich in {native_name(current_native)}")
            switch_native.setToolTip(
                f"This card is explained in {native_name(entry.native_language)}. "
                f"Ask Gemini again in {native_name(current_native)}.")
            switch_native.clicked.connect(self._reenrich_in_current_native)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.setDefault(True)
        save.setMinimumWidth(96)
        save.clicked.connect(self._save)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(16, 12, 16, 14)
        buttons.addWidget(delete)
        buttons.addSpacing(12)
        buttons.addWidget(reset)
        buttons.addWidget(reenrich)
        if switch_native is not None:
            buttons.addWidget(switch_native)
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addWidget(save)
        footer = QFrame()
        footer.setObjectName("dialogFooter")
        footer.setLayout(buttons)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(scroll, 1)
        layout.addWidget(footer)

        for edit in (self.term, self.sentence, self.source, self.tags,
                     *[w for _, s, t in self._examples for w in (s, t)]):
            edit.textEdited.connect(self._mark_dirty)
        for edit in (self.meaning, self.notes):
            edit.textChanged.connect(self._mark_dirty)
        self.accent.currentIndexChanged.connect(self._mark_dirty)

    def _status_banner(self, status: str, error_msg: str | None) -> QFrame | None:
        if status == "enriched" and not error_msg:
            return None
        if status == "failed":
            reason = (error_msg or "").strip().rstrip(".")
            name, color = "bannerError", ERROR
            text = f"Enrichment failed{': ' + reason if reason else ''}. Use Re-enrich to try again."
        else:
            name, color = "banner", WARNING
            text = "Enriching… the meaning and examples appear when Gemini finishes."
            if error_msg:
                text += f" ({error_msg})"
        banner = QFrame()
        banner.setObjectName(name)
        row = QHBoxLayout(banner)
        row.setContentsMargins(12, 8, 12, 8)
        icon = label()
        icon.setText(glyph_html(Glyph.WARNING, color, 11))
        row.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(label(text, wrap=True), 1)
        return banner

    def _with_audio(self, edit: QLineEdit, audio: dict, kind: str, ref_id: int | None) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(edit, 1)
        for speed, tip in (("normal", "Play"), ("slow", "Play slowly")):
            path = audio.get((kind, ref_id, speed))
            button = QToolButton()
            if speed == "normal":
                button.setIcon(glyph_icon(Glyph.PLAY, TEXT, size=16))
            else:
                button.setText("Slow")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            available = path is not None and path.exists()
            button.setEnabled(available)
            button.setToolTip(tip if available else "Audio not generated yet")
            button.setAccessibleName(tip)
            button.clicked.connect(lambda _checked=False, p=path: self._player.play(p))
            h.addWidget(button)
        return row

    def _mark_dirty(self, *_args) -> None:
        self._dirty = True

    def _confirm(self, text: str, action: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, "ImmersionVault", text, parent=self)
        ok = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(ok)
        box.exec()
        return box.clickedButton() is ok

    def reject(self) -> None:
        if self._dirty and not self._confirm("You have unsaved changes. Discard them?", "Discard"):
            return
        super().reject()

    def _save(self) -> None:
        term = self.term.text().strip()
        if not term:
            QMessageBox.warning(self, "ImmersionVault", "The term cannot be empty.")
            self.term.setFocus()
            return
        edits = CardEdits(
            term=term,
            context_sentence=self.sentence.text().strip() or None,
            source=self.source.text().strip() or None,
            meaning_native=self.meaning.toPlainText().strip() or None,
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
        if not self._confirm("Ask Gemini again? The meaning, notes and examples will be replaced, "
                             "including any edits you made to them.", "Re-enrich"):
            return
        repo.set_pending(self._conn, self._entry_id)
        self._on_changed(True)
        self.accept()

    def _reenrich_in_current_native(self) -> None:
        name = native_name(self._current_native)
        if not self._confirm(f"Ask Gemini again in {name}? The meaning, notes and examples "
                             "will be replaced.", "Re-enrich"):
            return
        card_service.reenrich_in(self._conn, self._entry_id, self._current_native)
        self._on_changed(True)
        self.accept()

    def _reset(self) -> None:
        if not self._confirm("Move this card back to daily review? Its progress is reset.",
                             "Reset progress"):
            return
        repo.reset_srs(self._conn, self._entry_id, date.today())
        self._on_changed(False)
        self.accept()

    def _delete(self) -> None:
        if self._confirm("Delete this card permanently? This can't be undone.", "Delete"):
            repo.delete_entry(self._conn, self._entry_id)
            self._on_changed(False)
            self.accept()
