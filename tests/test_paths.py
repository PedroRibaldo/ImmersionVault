import sys
from pathlib import Path

from immersionvault import paths


def test_dev_data_dir_is_project_data_folder():
    expected = Path(paths.__file__).resolve().parent.parent / "data"
    assert paths.data_dir() == expected


def test_frozen_data_dir_is_exe_folder(monkeypatch, tmp_path):
    exe = tmp_path / "ImmersionVault.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert paths.data_dir() == tmp_path.resolve()


def test_file_locations(tmp_path):
    assert paths.db_path(tmp_path) == tmp_path / "vocab.db"
    assert paths.audio_dir(tmp_path) == tmp_path / "audio"
    assert paths.settings_path(tmp_path) == tmp_path / "settings.json"


def test_onedrive_detection():
    assert paths.is_inside_onedrive(Path(r"C:\Users\pedro\OneDrive\Desktop\x"))
    assert paths.is_inside_onedrive(Path(r"C:\Users\pedro\OneDrive - Acme\x"))
    assert not paths.is_inside_onedrive(Path(r"C:\ImmersionVault"))
