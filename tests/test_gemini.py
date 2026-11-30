import json

import pytest
import requests

from immersionvault.enrichment import gemini
from immersionvault.languages import NATIVES, TARGETS

GOOD = {
    "meaning": "legal, bacana",
    "grammar_notes": "adjetivo invariável",
    "part_of_speech": "Adjective",
    "register": "informal",
    "region": "Venezuela",
    "examples": [
        {"sentence": "¡Qué chévere tu casa!", "translation": "Que legal sua casa!"},
        {"sentence": "La fiesta estuvo chévere.", "translation": "A festa foi bacana."},
    ],
}


def body_for(payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class FakeResponse:
    def __init__(self, status_code, body=None, text=""):
        self.status_code = status_code
        self._body = body
        self.text = text or (json.dumps(body) if body is not None else "")

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class FakeHttp:
    def __init__(self, response=None, exc=None):
        self.response, self.exc, self.calls = response, exc, []

    def post(self, url, **kwargs):
        self.calls.append(("post", url, kwargs))
        if self.exc:
            raise self.exc
        return self.response

    def get(self, url, **kwargs):
        self.calls.append(("get", url, kwargs))
        if self.exc:
            raise self.exc
        return self.response


def call(http, **kw):
    return gemini.enrich("chévere", "¡Qué chévere!", api_key="k", model="m",
                         target=TARGETS["es"], native=NATIVES["pt-BR"], http=http, **kw)


def test_prompt_includes_term_sentence_and_languages():
    p = gemini.build_prompt("chévere", "¡Qué chévere!", TARGETS["es"], NATIVES["pt-BR"])
    assert "chévere" in p and "¡Qué chévere!" in p
    assert "native Brazilian Portuguese speaker learn Spanish" in p
    assert TARGETS["es"].grammar_hint in p and "Spain, Mexico, Argentina" in p


def test_prompt_without_sentence_asks_for_common_meaning():
    p = gemini.build_prompt("chévere", None, TARGETS["es"], NATIVES["pt-BR"])
    assert "No context sentence" in p


def test_prompt_for_english_learner_writing_in_german():
    p = gemini.build_prompt("give up", None, TARGETS["en"], NATIVES["de"])
    assert "native German speaker learn English" in p
    assert "phrasal verb" in p and "US, UK, Australia" in p
    assert "written in German" in p and "Spanish" not in p


def test_successful_enrichment_and_request_shape():
    http = FakeHttp(FakeResponse(200, body_for(GOOD)))
    result = call(http)
    assert result.meaning == "legal, bacana"
    assert result.register == "informal"
    assert result.region == "Venezuela"
    assert result.examples[0] == ("¡Qué chévere tu casa!", "Que legal sua casa!")
    _, url, kwargs = http.calls[0]
    assert url.endswith("/models/m:generateContent")
    assert kwargs["headers"]["x-goog-api-key"] == "k"
    assert kwargs["json"]["generationConfig"]["responseMimeType"] == "application/json"


def test_missing_key_raises_auth_error():
    with pytest.raises(gemini.AuthError):
        gemini.enrich("x", None, api_key="", model="m", target=TARGETS["es"],
                      native=NATIVES["pt-BR"], http=FakeHttp())


def test_429_raises_rate_limited():
    with pytest.raises(gemini.RateLimited):
        call(FakeHttp(FakeResponse(429, text="quota")))


def test_403_raises_auth_error():
    with pytest.raises(gemini.AuthError):
        call(FakeHttp(FakeResponse(403, text="denied")))


def test_400_invalid_key_raises_auth_error():
    with pytest.raises(gemini.AuthError):
        call(FakeHttp(FakeResponse(400, text='{"reason": "API_KEY_INVALID"}')))


def test_500_and_connection_errors_raise_network_error():
    with pytest.raises(gemini.NetworkError):
        call(FakeHttp(FakeResponse(503, text="down")))
    with pytest.raises(gemini.NetworkError):
        call(FakeHttp(exc=requests.ConnectionError("offline")))


def test_non_json_text_raises_invalid_response():
    with pytest.raises(gemini.InvalidResponse):
        call(FakeHttp(FakeResponse(200, body_for("not json {"))))


def test_wrong_shape_raises_invalid_response():
    with pytest.raises(gemini.InvalidResponse):
        call(FakeHttp(FakeResponse(200, {"candidates": []})))


def test_too_few_examples_raises_invalid_response():
    bad = dict(GOOD, examples=GOOD["examples"][:1])
    with pytest.raises(gemini.InvalidResponse):
        call(FakeHttp(FakeResponse(200, body_for(bad))))


def test_unknown_register_becomes_neutral_and_null_region_string_becomes_none():
    odd = dict(GOOD, register="weird", region="null")
    r = call(FakeHttp(FakeResponse(200, body_for(odd))))
    assert r.register == "neutral" and r.region is None


def test_404_raises_model_unavailable():
    with pytest.raises(gemini.ModelUnavailable):
        call(FakeHttp(FakeResponse(404, text="no longer available")))


def test_check_key_ok_and_rejected():
    gemini.check_key("k", "m", http=FakeHttp(FakeResponse(200, {})))
    with pytest.raises(gemini.AuthError):
        gemini.check_key("k", "m", http=FakeHttp(FakeResponse(400, text="bad key")))
    with pytest.raises(gemini.ModelUnavailable):
        gemini.check_key("k", "m", http=FakeHttp(FakeResponse(404, text="no model")))
