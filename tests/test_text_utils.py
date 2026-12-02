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


from immersionvault.text_utils import find_term_spans, like_pattern, unaccent  # noqa: E402


def test_unaccent_folds_curly_apostrophes():
    assert unaccent("l’acqua") == "l'acqua"
    assert unaccent("don‘t") == "don't"
    assert unaccent("cʼè") == "c'e"


def test_italian_elision_matches():
    assert find_term_spans("Bevo l’acqua fresca.", "l'acqua") == [(5, 12)]
    assert find_term_spans("Bevo l'acqua fresca.", "acqua") == [(7, 12)]
    assert find_term_spans("È la fine dell’anno.", "dell'anno") == [(10, 19)]
    assert find_term_spans("Qui c’è il sole.", "c'è") == [(4, 7)]


def test_italian_accented_endings_match_without_accents():
    assert find_term_spans("Non so perché.", "perche") == [(7, 13)]
    assert find_term_spans("Una città bella.", "città") == [(4, 9)]


def test_english_contractions_and_hyphens():
    assert find_term_spans("I don’t know.", "don't") == [(2, 7)]
    assert find_term_spans("A well-known fact.", "well-known") == [(2, 12)]
    assert find_term_spans("A well-known fact.", "known") == [(7, 12)]


def test_like_pattern_folds_apostrophes():
    assert like_pattern("l’acqua") == "%l'acqua%"


from immersionvault.text_utils import term_key  # noqa: E402


def test_term_key_folds_case_accents_apostrophes_and_spaces():
    assert term_key("  Canción ") == "cancion"
    assert term_key("CANCIÓN") == "cancion"
    assert term_key("echar   de\tmenos") == "echar de menos"
    assert term_key("l’acqua") == "l'acqua"


def test_term_key_empty():
    assert term_key("   ") == ""
    assert term_key("") == ""
    assert term_key(None) == ""
