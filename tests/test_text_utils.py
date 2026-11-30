from immersionvault.text_utils import (
    MAX_PREFILL_CHARS, clipboard_prefill, like_pattern, parse_tags, unaccent,
)


def test_unaccent_strips_diacritics_and_casefolds():
    assert unaccent("Canción ÑANDÚ") == "cancion nandu"


def test_unaccent_none_passthrough():
    assert unaccent(None) is None


def test_clipboard_prefill_collapses_whitespace():
    assert clipboard_prefill("  ¿Qué  onda,\r\n güey? ") == "¿Qué onda, güey?"


def test_clipboard_prefill_empty_and_none():
    assert clipboard_prefill(None) == ""
    assert clipboard_prefill("   ") == ""


def test_clipboard_prefill_rejects_long_text():
    assert clipboard_prefill("a" * (MAX_PREFILL_CHARS + 1)) == ""
    assert clipboard_prefill("a" * MAX_PREFILL_CHARS) == "a" * MAX_PREFILL_CHARS


def test_parse_tags_trims_and_dedupes_case_insensitively():
    assert parse_tags(" La Casa de Papel , slang,,SLANG, ") == ["La Casa de Papel", "slang"]


def test_parse_tags_empty():
    assert parse_tags("") == []


def test_like_pattern_unaccents_and_escapes():
    assert like_pattern("Canción") == "%cancion%"
    assert like_pattern("50%_off") == "%50\\%\\_off%"
