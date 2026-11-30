"""Where data lives: next to the exe when frozen, <project>/data in development."""
from __future__ import annotations

import sys
from pathlib import Path


def data_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent / "data"


def db_path(base: Path) -> Path:
    return base / "vocab.db"


def audio_dir(base: Path) -> Path:
    return base / "audio"


def settings_path(base: Path) -> Path:
    return base / "settings.json"


def is_inside_onedrive(path: Path) -> bool:
    return any(part.casefold().startswith("onedrive") for part in path.parts)
