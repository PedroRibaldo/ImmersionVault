"""Small text helpers shared by the DB layer and the UI."""
from __future__ import annotations

import unicodedata

MAX_PREFILL_CHARS = 300

# Typographic apostrophes in subtitles vs the straight one people type.
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})


def unaccent(s: str | None) -> str | None:
    """Remove diacritics, fold apostrophes and casefold, so 'Canción' matches 'cancion'."""
    if s is None:
        return None
    decomposed = unicodedata.normalize("NFD", s.translate(_APOSTROPHES))
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return stripped.casefold()


def term_key(text: str | None) -> str:
    """Comparison key for 'same term': collapse whitespace, then unaccent (accents, case, apostrophes)."""
    return unaccent(" ".join((text or "").split())) or ""


def clipboard_prefill(text: str | None) -> str:
    """Text to pre-fill the capture 'Sentence' field with, or '' if unsuitable."""
    if not text:
        return ""
    collapsed = " ".join(text.split())
    if len(collapsed) > MAX_PREFILL_CHARS:
        return ""
    return collapsed


def parse_tags(text: str) -> list[str]:
    """Split a comma-separated tag string; trim, drop blanks, dedupe ignoring case."""
    result: list[str] = []
    seen: set[str] = set()
    for part in text.split(","):
        tag = " ".join(part.split())
        if tag and tag.casefold() not in seen:
            result.append(tag)
            seen.add(tag.casefold())
    return result


def like_pattern(text: str) -> str:
    """Build a LIKE pattern (use with ESCAPE '\\') matching unaccented text anywhere."""
    base = unaccent(text.strip()) or ""
    escaped = base.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _fold_char(ch: str) -> str:
    """One-char accent/case fold; falls back to lower() when folding would change length."""
    folded = unaccent(ch) or ""
    return folded if len(folded) == 1 else ch.lower()


def find_term_spans(sentence: str, term: str) -> list[tuple[int, int]]:
    """(start, end) indices of whole-word, accent/case-insensitive matches of term in sentence."""
    needle = "".join(_fold_char(c) for c in term.strip())
    if not needle:
        return []
    hay = "".join(_fold_char(c) for c in sentence)
    spans: list[tuple[int, int]] = []
    start = hay.find(needle)
    while start != -1:
        end = start + len(needle)
        before_ok = start == 0 or not hay[start - 1].isalnum()
        after_ok = end == len(hay) or not hay[end].isalnum()
        if before_ok and after_ok:
            spans.append((start, end))
        start = hay.find(needle, end if before_ok and after_ok else start + 1)
    return spans


def highlight_html(sentence: str, term: str, color: str) -> str:
    """HTML-escaped sentence with every match of term wrapped in a coloured bold span."""
    import html

    parts: list[str] = []
    cursor = 0
    for start, end in find_term_spans(sentence, term):
        parts.append(html.escape(sentence[cursor:start], quote=False))
        parts.append(f'<span style="color:{color}; font-weight:600">'
                     f"{html.escape(sentence[start:end], quote=False)}</span>")
        cursor = end
    parts.append(html.escape(sentence[cursor:], quote=False))
    return "".join(parts)
