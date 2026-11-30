"""Google Gemini REST client (free tier) returning validated structured JSON."""
from __future__ import annotations

import json
from dataclasses import dataclass

import requests

from immersionvault.languages import NATIVE_LANGUAGE_NAME

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
REGISTERS = ("neutral", "formal", "informal", "slang", "vulgar")

# Tried in order after the configured model when it is busy (503/429/timeout) or retired (404).
# The "-lite-latest" alias follows Google's newest free lite model; the pinned one is a backup.
FALLBACK_MODELS = ("gemini-flash-lite-latest", "gemini-3.5-flash-lite")

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "meaning_pt": {"type": "STRING"},
        "grammar_notes": {"type": "STRING"},
        "part_of_speech": {"type": "STRING"},
        "register": {"type": "STRING", "enum": list(REGISTERS)},
        "region": {"type": "STRING", "nullable": True},
        "examples": {
            "type": "ARRAY",
            "minItems": 2,
            "maxItems": 2,
            "items": {
                "type": "OBJECT",
                "properties": {
                    "sentence": {"type": "STRING"},
                    "translation_pt": {"type": "STRING"},
                },
                "required": ["sentence", "translation_pt"],
            },
        },
    },
    "required": ["meaning_pt", "grammar_notes", "part_of_speech", "register", "region", "examples"],
}


class GeminiError(Exception):
    """Base class for Gemini failures."""


class AuthError(GeminiError):
    """Missing or rejected API key."""


class RateLimited(GeminiError):
    """HTTP 429: retry later."""


class NetworkError(GeminiError):
    """Offline, timeout, or server-side error: retry later."""


class InvalidResponse(GeminiError):
    """Response could not be parsed/validated."""


class ModelUnavailable(GeminiError):
    """HTTP 404: the model name does not exist (or was retired) for this key."""


@dataclass(frozen=True)
class Enrichment:
    meaning_pt: str
    grammar_notes: str
    part_of_speech: str
    register: str
    region: str | None
    examples: list[tuple[str, str]]


def build_prompt(term: str, sentence: str | None, language_name: str, native_name: str) -> str:
    if sentence:
        context = f'Sentence where the learner found it: "{sentence}"'
        meaning_rule = "the meaning of the term as used in that sentence"
    else:
        context = "No context sentence was provided."
        meaning_rule = "the most common meaning of the term"
    return (
        f"You are helping a native {native_name} speaker learn {language_name} through immersion.\n"
        f'Term: "{term}"\n'
        f"{context}\n\n"
        "Fill in the JSON fields:\n"
        f"- meaning_pt: {meaning_rule}, written in {native_name}. At most two short sentences. "
        "For idioms or slang, explain the sense, not a literal translation.\n"
        f"- grammar_notes: in {native_name}, brief notes: gender for nouns, infinitive plus "
        "tense/person for conjugated verbs, irregularities.\n"
        "- part_of_speech: one short lowercase English label (noun, verb, adjective, adverb, "
        "expression, ...).\n"
        "- register: one of neutral, formal, informal, slang, vulgar.\n"
        "- region: the country or region where this usage is typical (e.g. Spain, Mexico, "
        "Argentina), or null if it is used broadly.\n"
        f"- examples: exactly two natural, everyday {language_name} sentences using the term with "
        f"the same meaning, each with a {native_name} translation.\n"
    )


def parse_response(body: dict) -> Enrichment:
    try:
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise InvalidResponse(f"unexpected response shape: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidResponse("response is not a JSON object")

    meaning = data.get("meaning_pt")
    if not isinstance(meaning, str) or not meaning.strip():
        raise InvalidResponse("missing meaning_pt")

    raw_examples = data.get("examples")
    if not isinstance(raw_examples, list) or len(raw_examples) < 2:
        raise InvalidResponse("expected two examples")
    examples: list[tuple[str, str]] = []
    for item in raw_examples[:2]:
        if not isinstance(item, dict) or not str(item.get("sentence") or "").strip():
            raise InvalidResponse("malformed example")
        examples.append((str(item["sentence"]).strip(), str(item.get("translation_pt") or "").strip()))

    register = data.get("register")
    if register not in REGISTERS:
        register = "neutral"
    region = data.get("region")
    if not isinstance(region, str) or region.strip().lower() in ("", "null", "none"):
        region = None
    else:
        region = region.strip()

    return Enrichment(
        meaning_pt=meaning.strip(),
        grammar_notes=str(data.get("grammar_notes") or "").strip(),
        part_of_speech=str(data.get("part_of_speech") or "").strip(),
        register=register,
        region=region,
        examples=examples,
    )


def _raise_for_status(status: int, text: str) -> None:
    if status == 200:
        return
    if status == 429:
        raise RateLimited("Gemini rate limit reached")
    if status in (401, 403) or (status == 400 and "api_key" in text.lower().replace(" ", "_")):
        raise AuthError("The Gemini API key was rejected")
    if status == 404:
        raise ModelUnavailable("Gemini model not found or retired")
    if status >= 500:
        raise NetworkError(f"Gemini server error {status}")
    raise InvalidResponse(f"HTTP {status}: {text[:200]}")


def enrich(
    term: str, sentence: str | None, *, api_key: str, model: str,
    language_name: str = "Spanish", native_name: str = NATIVE_LANGUAGE_NAME,
    http=None, timeout: float = 30,
) -> Enrichment:
    if not api_key.strip():
        raise AuthError("No Gemini API key set")
    http = http or requests
    payload = {
        "contents": [{"parts": [{"text": build_prompt(term, sentence, language_name, native_name)}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "temperature": 0.3,
        },
    }
    try:
        response = http.post(
            f"{API_BASE}/{model}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload, timeout=timeout,
        )
    except requests.RequestException as exc:
        raise NetworkError(str(exc)) from exc
    _raise_for_status(response.status_code, response.text)
    try:
        body = response.json()
    except ValueError as exc:
        raise InvalidResponse("response body is not JSON") from exc
    return parse_response(body)


def check_key(api_key: str, model: str, *, http=None, timeout: float = 10) -> None:
    """Cheap validity check: fetch model metadata (uses no generation quota)."""
    if not api_key.strip():
        raise AuthError("No Gemini API key set")
    http = http or requests
    try:
        response = http.get(f"{API_BASE}/{model}", headers={"x-goog-api-key": api_key}, timeout=timeout)
    except requests.RequestException as exc:
        raise NetworkError(str(exc)) from exc
    if response.status_code == 404:
        raise ModelUnavailable(f"Model '{model}' not found")
    if response.status_code == 400:
        raise AuthError("The Gemini API key was rejected")
    _raise_for_status(response.status_code, response.text)
