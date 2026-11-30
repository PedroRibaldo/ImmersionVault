"""Where data lives: %LOCALAPPDATA% (or next to the exe in portable mode); <project>/data in development."""
from __future__ import annotations

import os
import sys
from pathlib import Path


APP_DIR_NAME = "ImmersionVault"
PORTABLE_MARKER = "portable.txt"


def data_dir(*, frozen: bool | None = None, executable: str | None = None,
             local_appdata: str | None = None) -> Path:
    """Development: <project>/data. Installed: %LOCALAPPDATA%/ImmersionVault, unless the exe
    folder holds portable.txt or an existing vocab.db (portable mode)."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return Path(__file__).resolve().parent.parent / "data"
    exe_dir = Path(executable or sys.executable).resolve().parent
    if (exe_dir / PORTABLE_MARKER).exists() or (exe_dir / "vocab.db").exists():
        return exe_dir
    base = local_appdata or os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_DIR_NAME


def db_path(base: Path) -> Path:
    return base / "vocab.db"


def audio_dir(base: Path) -> Path:
    return base / "audio"


def settings_path(base: Path) -> Path:
    return base / "settings.json"


def is_inside_onedrive(path: Path) -> bool:
    return any(part.casefold().startswith("onedrive") for part in path.parts)
