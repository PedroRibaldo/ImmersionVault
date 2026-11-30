"""Export options. The writing itself lives in export_service (Qt-free)."""
from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QRadioButton, QVBoxLayout, QWidget,
)

from immersionvault.export_service import ExportOptions
from immersionvault.languages import target_name
from immersionvault.ui.theme import form_label, label, make_form


def default_filename(options: ExportOptions, today: date) -> str:
    scope = target_name(options.language) if options.language else "All"
    return f"ImmersionVault-{scope}-{today.isoformat()}.{options.fmt}"


class ExportDialog(QDialog):
    def __init__(self, active_language: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export cards")
        self.setMinimumWidth(460)

        self.anki = QRadioButton("Anki deck (.apkg), with audio")
        self.anki.setChecked(True)
        self.csv = QRadioButton("CSV spreadsheet (.csv)")
        formats = QWidget()
        formats_layout = QVBoxLayout(formats)
        formats_layout.setContentsMargins(0, 0, 0, 0)
        formats_layout.addWidget(self.anki)
        formats_layout.addWidget(self.csv)

        self.language = QComboBox()
        self.language.addItem(target_name(active_language), active_language)
        self.language.addItem("All languages", None)

        self.include_unenriched = QCheckBox("Also cards that are still enriching or failed")
        self.include_audio = QCheckBox("Include audio")
        self.include_audio.setChecked(True)
        self.csv.toggled.connect(lambda on: self.include_audio.setEnabled(not on))

        form = make_form()
        form.addRow(form_label("Format"), formats)
        form.addRow(form_label("Cards"), self.language)
        form.addRow(form_label(""), self.include_unenriched)
        form.addRow(form_label(""), self.include_audio)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export…")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(label("Anki re-imports update existing cards instead of duplicating "
                               "them. Review progress is not exported.", "hint", wrap=True))
        layout.addLayout(form)
        layout.addWidget(buttons)

    def options(self) -> ExportOptions:
        is_csv = self.csv.isChecked()
        return ExportOptions(
            fmt="csv" if is_csv else "apkg",
            language=self.language.currentData(),
            include_unenriched=self.include_unenriched.isChecked(),
            include_audio=self.include_audio.isChecked() and not is_csv,
        )
