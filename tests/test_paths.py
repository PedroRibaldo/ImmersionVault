import sys
from pathlib import Path

from immersionvault import paths


def test_dev_data_dir_is_project_data_folder():
    expected = Path(paths.__file__).resolve().parent.parent / "data"
    assert paths.data_dir() == expected


def test_frozen_default_is_localappdata(tmp_path):
    exe = tmp_path / "app" / "ImmersionVault.exe"
    exe.parent.mkdir()
    local = tmp_path / "Local"
    assert paths.data_dir(frozen=True, executable=str(exe), local_appdata=str(local)) ==         local / "ImmersionVault"


def test_frozen_portable_marker_uses_exe_folder(tmp_path):
    (tmp_path / "portable.txt").write_text("", encoding="utf-8")
    exe = tmp_path / "ImmersionVault.exe"
    assert paths.data_dir(frozen=True, executable=str(exe),
                          local_appdata=str(tmp_path / "L")) == tmp_path.resolve()


def test_frozen_existing_db_next_to_exe_stays_portable(tmp_path):
    (tmp_path / "vocab.db").write_bytes(b"")
    exe = tmp_path / "ImmersionVault.exe"
    assert paths.data_dir(frozen=True, executable=str(exe),
                          local_appdata=str(tmp_path / "L")) == tmp_path.resolve()


def test_frozen_reads_environment(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "x" / "ImmersionVault.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LA"))
    assert paths.data_dir() == tmp_path / "LA" / "ImmersionVault"


def test_file_locations(tmp_path):
    assert paths.db_path(tmp_path) == tmp_path / "vocab.db"
    assert paths.audio_dir(tmp_path) == tmp_path / "audio"
    assert paths.settings_path(tmp_path) == tmp_path / "settings.json"


def test_onedrive_detection():
    assert paths.is_inside_onedrive(Path(r"C:\Users\pedro\OneDrive\Desktop\x"))
    assert paths.is_inside_onedrive(Path(r"C:\Users\pedro\OneDrive - Acme\x"))
    assert not paths.is_inside_onedrive(Path(r"C:\ImmersionVault"))
