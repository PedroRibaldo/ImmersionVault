"""Small text helpers shared by the DB layer and the UI."""
from __future__ import annotations

import unicodedata

MAX_PREFILL_CHARS = 300


def unaccent(s: str | None) -> str | None:
    """Remove diacritics and casefold, so 'Canción' matches 'cancion'."""
    if s is None:
        return None
    decomposed = unicodedata.normalize("NFD", s)
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return stripped.casefold()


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
