"""Write the PyInstaller version-info file (exe Properties -> Details) from __version__.

Usage: python packaging/make_version_file.py <output path>
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from immersionvault import __version__  # noqa: E402

COPYRIGHT = "Copyright (c) 2026 PedroRibaldo. MIT License."


def version_tuple(version: str) -> tuple[int, int, int, int]:
    parts = [int(p) for p in version.split(".")]
    return tuple((parts + [0, 0, 0, 0])[:4])  # type: ignore[return-value]


def version_info_text(version: str) -> str:
    v = version_tuple(version)
    strings = [
        ("CompanyName", "PedroRibaldo"),
        ("FileDescription", "ImmersionVault"),
        ("FileVersion", version),
        ("InternalName", "ImmersionVault"),
        ("LegalCopyright", COPYRIGHT),
        ("OriginalFilename", "ImmersionVault.exe"),
        ("ProductName", "ImmersionVault"),
        ("ProductVersion", version),
    ]
    structs = ",\n          ".join(f"StringStruct({k!r}, {val!r})" for k, val in strings)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
          {structs}])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])]),
  ]
)
"""


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(version_info_text(__version__), encoding="utf-8")
