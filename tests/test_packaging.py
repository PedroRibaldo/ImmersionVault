import ast
import re
import importlib.util
from pathlib import Path

import immersionvault

spec = importlib.util.spec_from_file_location(
    "make_version_file", Path(__file__).parent.parent / "packaging" / "make_version_file.py")
mvf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mvf)


def test_package_version_is_semver():
    # Bumped by hand before each release tag (vX.Y.Z must match it); see CONTRIBUTING.md.
    assert re.fullmatch(r"\d+\.\d+\.\d+", immersionvault.__version__)


def test_version_tuple_pads_to_four_parts():
    assert mvf.version_tuple("1.0.0") == (1, 0, 0, 0)
    assert mvf.version_tuple("2.3") == (2, 3, 0, 0)


def test_version_info_is_a_valid_expression_with_fields():
    text = mvf.version_info_text("1.2.3")
    ast.parse(text, mode="eval")
    assert "filevers=(1, 2, 3, 0)" in text
    assert "StringStruct('FileVersion', '1.2.3')" in text
    assert "PedroRibaldo" in text and "ImmersionVault.exe" in text
