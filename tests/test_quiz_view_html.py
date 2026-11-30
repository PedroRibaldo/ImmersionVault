from immersionvault.srs.session import QuizCard
from immersionvault.ui.quiz_view import answer_html, key_legend_html, prompt_html
from immersionvault.ui.theme import Glyph


def card(mode, sentence="¡Qué chévere está!", translation=None, term="chévere"):
    return QuizCard(entry_id=1, mode=mode, term=term, meaning_native="legal <ok>", grammar_notes="adj",
                    sentence=sentence, sentence_translation=translation)


def test_listen_prompt_hides_all_text():
    html = prompt_html(card("listen"))
    assert "chévere" not in html and Glyph.VOLUME in html


def test_context_prompt_highlights_term():
    html = prompt_html(card("context"))
    assert "<span" in html and "chévere</span>" in html and "focus:" not in html


def test_context_prompt_without_literal_match_shows_focus_hint():
    html = prompt_html(card("context", sentence="Tengo hambre.", term="tener"))
    assert "focus: tener" in html


def test_flashcard_prompt_shows_only_term():
    html = prompt_html(card("flashcard"))
    assert "chévere" in html and "está" not in html


def test_answer_contains_meaning_notes_sentence_and_escapes():
    html = answer_html(card("context", translation="Que legal!"))
    assert "legal &lt;ok&gt;" in html and "adj" in html and "Que legal!" in html
    assert "chévere</span>" in html


def test_key_legend_escapes_and_lists_every_key():
    html = key_legend_html([("Space", "show answer"), ("<R>", "replay")])
    assert "Space" in html and "show answer" in html and "&lt;R&gt;" in html
