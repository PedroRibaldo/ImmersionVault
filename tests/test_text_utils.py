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


from immersionvault.text_utils import find_term_spans, highlight_html


def test_find_term_spans_is_case_and_accent_insensitive():
    assert find_term_spans("¡Qué CHEVERE está! Muy chévere.", "chévere") == [(5, 12), (23, 30)]


def test_find_term_spans_multiword_and_missing():
    assert find_term_spans("No me da la gana, tío.", "me da la gana") == [(3, 16)]
    assert find_term_spans("Tengo hambre.", "tener") == []


def test_find_term_spans_whole_words_only():
    assert find_term_spans("vale, valencia", "vale") == [(0, 4)]


def test_highlight_html_escapes_and_wraps():
    html = highlight_html("<b>¡Qué chévere!</b>", "chevere", "#abc")
    assert html == '&lt;b&gt;¡Qué <span style="color:#abc; font-weight:600">chévere</span>!&lt;/b&gt;'
