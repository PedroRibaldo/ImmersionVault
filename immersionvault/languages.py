"""Per-language configuration. Adding a language = adding an entry here (see CONTRIBUTING)."""
from __future__ import annotations

from dataclasses import dataclass

from immersionvault.text_utils import unaccent

@dataclass(frozen=True)
class Voice:
    label: str
    female: str
    male: str


@dataclass(frozen=True)
class TargetLanguage:
    code: str
    name: str
    voices: dict[str, Voice]          # region code -> voice; first = fallback
    region_aliases: dict[str, str]    # unaccented + casefolded name -> region code
    grammar_hint: str                 # what grammar_notes must cover
    region_examples: str              # examples for the prompt's "region" field


@dataclass(frozen=True)
class NativeLanguage:
    code: str
    name: str

    @property
    def base(self) -> str:
        return self.code.split("-")[0].lower()


TARGETS: dict[str, TargetLanguage] = {
    "es": TargetLanguage(
        code="es", name="Spanish",
        voices={
            "es-MX": Voice("Mexico", "es-MX-DaliaNeural", "es-MX-JorgeNeural"),
            "es-ES": Voice("Spain", "es-ES-ElviraNeural", "es-ES-AlvaroNeural"),
            "es-AR": Voice("Argentina", "es-AR-ElenaNeural", "es-AR-TomasNeural"),
            "es-CO": Voice("Colombia", "es-CO-SalomeNeural", "es-CO-GonzaloNeural"),
            "es-CL": Voice("Chile", "es-CL-CatalinaNeural", "es-CL-LorenzoNeural"),
            "es-US": Voice("United States (Latino)", "es-US-PalomaNeural", "es-US-AlonsoNeural"),
        },
        region_aliases={
            "spain": "es-ES", "espana": "es-ES",
            "mexico": "es-MX",
            "argentina": "es-AR", "rioplatense": "es-AR",
            "colombia": "es-CO",
            "chile": "es-CL",
            "united states": "es-US", "usa": "es-US", "us": "es-US",
        },
        grammar_hint="gender for nouns, infinitive plus tense/person for conjugated verbs, "
                     "irregularities",
        region_examples="Spain, Mexico, Argentina",
    ),
    "en": TargetLanguage(
        code="en", name="English",
        voices={
            "en-US": Voice("United States", "en-US-JennyNeural", "en-US-GuyNeural"),
            "en-GB": Voice("United Kingdom", "en-GB-SoniaNeural", "en-GB-RyanNeural"),
            "en-AU": Voice("Australia", "en-AU-NatashaNeural", "en-AU-WilliamMultilingualNeural"),
            "en-CA": Voice("Canada", "en-CA-ClaraNeural", "en-CA-LiamNeural"),
            "en-IE": Voice("Ireland", "en-IE-EmilyNeural", "en-IE-ConnorNeural"),
            "en-IN": Voice("India", "en-IN-NeerjaNeural", "en-IN-PrabhatNeural"),
        },
        region_aliases={
            "united states": "en-US", "usa": "en-US", "us": "en-US", "america": "en-US",
            "american": "en-US",
            "united kingdom": "en-GB", "uk": "en-GB", "britain": "en-GB",
            "great britain": "en-GB", "england": "en-GB", "british": "en-GB",
            "australia": "en-AU", "canada": "en-CA", "ireland": "en-IE", "india": "en-IN",
        },
        grammar_hint="irregular past and past participle forms for verbs, whether a phrasal "
                     "verb is separable, countable vs uncountable for nouns, British vs "
                     "American spelling where relevant",
        region_examples="US, UK, Australia",
    ),
    "it": TargetLanguage(
        code="it", name="Italian",
        voices={
            "it-IT": Voice("Italy", "it-IT-ElsaNeural", "it-IT-DiegoNeural"),
        },
        region_aliases={"italy": "it-IT", "italia": "it-IT"},
        grammar_hint="gender and plural for nouns, infinitive plus tense/person for "
                     "conjugated verbs, the auxiliary (essere or avere), irregularities",
        region_examples="northern Italy, Rome, Naples",
    ),
}

NATIVES: dict[str, NativeLanguage] = {
    n.code: n for n in (
        NativeLanguage("pt-BR", "Brazilian Portuguese"),
        NativeLanguage("en", "English"),
        NativeLanguage("es", "Spanish"),
        NativeLanguage("it", "Italian"),
        NativeLanguage("fr", "French"),
        NativeLanguage("de", "German"),
    )
}


def target(code: str) -> TargetLanguage:
    return TARGETS[code]


def target_name(code: str) -> str:
    lang = TARGETS.get(code)
    return lang.name if lang else code


def native(code: str) -> NativeLanguage:
    return NATIVES.get(code) or NativeLanguage(code, code)


def native_name(code: str) -> str:
    return native(code).name


def valid_pair(native_code: str, target_code: str) -> bool:
    if native_code not in NATIVES or target_code not in TARGETS:
        return False
    return NATIVES[native_code].base != target_code


def regions(language: str) -> list[tuple[str, str]]:
    lang = TARGETS.get(language)
    return [(code, v.label) for code, v in lang.voices.items()] if lang else []


def region_label(language: str, code: str) -> str:
    lang = TARGETS.get(language)
    voice = lang.voices.get(code) if lang else None
    return voice.label if voice else code


def resolve_region(language: str, region: str | None) -> str:
    voices = TARGETS[language].voices
    return region if region in voices else next(iter(voices))


def voice_for(language: str, region: str | None, gender: str) -> str:
    voice = TARGETS[language].voices[resolve_region(language, region)]
    return voice.male if gender == "male" else voice.female


def region_from_label(language: str, label: str | None) -> str | None:
    lang = TARGETS.get(language)
    if lang is None or not label or not label.strip():
        return None
    key = unaccent(label.strip())
    for code, voice in lang.voices.items():
        if code.casefold() == key or unaccent(voice.label) == key:
            return code
    return lang.region_aliases.get(key)
