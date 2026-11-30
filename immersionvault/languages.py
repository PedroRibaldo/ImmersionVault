"""Per-language configuration. Adding a language = adding entries here."""
from __future__ import annotations

from immersionvault.text_utils import unaccent

NATIVE_LANGUAGE_NAME = "Brazilian Portuguese"

LANGUAGE_NAMES: dict[str, str] = {"es": "Spanish"}

# language -> region code -> label + edge-tts voices. First region = fallback.
VOICES: dict[str, dict[str, dict[str, str]]] = {
    "es": {
        "es-MX": {"label": "Mexico", "female": "es-MX-DaliaNeural", "male": "es-MX-JorgeNeural"},
        "es-ES": {"label": "Spain", "female": "es-ES-ElviraNeural", "male": "es-ES-AlvaroNeural"},
        "es-AR": {"label": "Argentina", "female": "es-AR-ElenaNeural", "male": "es-AR-TomasNeural"},
        "es-CO": {"label": "Colombia", "female": "es-CO-SalomeNeural", "male": "es-CO-GonzaloNeural"},
        "es-CL": {"label": "Chile", "female": "es-CL-CatalinaNeural", "male": "es-CL-LorenzoNeural"},
        "es-US": {"label": "United States (Latino)", "female": "es-US-PalomaNeural", "male": "es-US-AlonsoNeural"},
    },
}

# Extra names Gemini might return for a region (already unaccented + casefolded).
_REGION_ALIASES: dict[str, dict[str, str]] = {
    "es": {
        "spain": "es-ES", "espana": "es-ES",
        "mexico": "es-MX",
        "argentina": "es-AR", "rioplatense": "es-AR",
        "colombia": "es-CO",
        "chile": "es-CL",
        "united states": "es-US", "usa": "es-US", "us": "es-US",
    },
}


def regions(language: str) -> list[tuple[str, str]]:
    return [(code, info["label"]) for code, info in VOICES.get(language, {}).items()]


def region_label(language: str, code: str) -> str:
    return VOICES.get(language, {}).get(code, {}).get("label", code)


def voice_for(language: str, region: str | None, gender: str) -> str:
    table = VOICES[language]
    info = table.get(region or "") or next(iter(table.values()))
    return info.get(gender, info["female"])


def region_from_label(language: str, label: str | None) -> str | None:
    if not label or not label.strip():
        return None
    key = unaccent(label.strip())
    for code in VOICES.get(language, {}):
        if code.casefold() == key:
            return code
    for code, info in VOICES.get(language, {}).items():
        if unaccent(info["label"]) == key:
            return code
    return _REGION_ALIASES.get(language, {}).get(key)
