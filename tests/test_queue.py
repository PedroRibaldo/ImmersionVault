from datetime import date
from pathlib import Path

from immersionvault.config import Settings
from immersionvault.db import repo
from immersionvault.enrichment import gemini, queue, tts
from immersionvault.enrichment.queue import Outcome

TODAY = date(2026, 12, 1)
SETTINGS = Settings(gemini_api_key="k")
RESULT = gemini.Enrichment(
    meaning="legal", grammar_notes="adj", part_of_speech="adjective",
    register="informal", region="Spain",
    examples=[("Uno.", "Um."), ("Dos.", "Dois.")],
)


def ok_enrich(*args, **kwargs):
    return RESULT


def fake_synth(text, voice, speed, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    p = Path(out_dir) / tts.audio_filename(text, voice, speed)
    p.write_bytes(b"x")
    return p


def failing_synth(*args, **kwargs):
    raise tts.TtsError("down")


def sequence(*items):
    """enrich_fn that returns/raises each item in turn."""
    it = iter(items)

    def fn(*args, **kwargs):
        item = next(it)
        if isinstance(item, Exception):
            raise item
        return item
    return fn


def run(conn, eid, tmp_path, **kw):
    kw.setdefault("enrich_fn", ok_enrich)
    kw.setdefault("synth_fn", fake_synth)
    return queue.process_entry(conn, eid, kw.pop("settings", SETTINGS), tmp_path, today=TODAY, **kw)


def test_success_enriches_and_creates_all_audio(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="chévere", context_sentence="¡Qué chévere!")
    assert run(conn, eid, tmp_path) is Outcome.DONE
    e = repo.get_entry(conn, eid)
    assert e.status == "enriched"
    assert e.voice_region == "es-ES"  # from Gemini's region "Spain"
    assert {t.name for t in e.tags} == {"adjective", "informal", "Spain"}
    assert len(repo.get_audio(conn, eid)) == 8  # (term + context + 2 examples) x 2 speeds
    assert repo.entries_needing_work(conn) == []


def test_user_chosen_accent_is_kept(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x", voice_region="es-AR")
    run(conn, eid, tmp_path)
    assert repo.get_entry(conn, eid).voice_region == "es-AR"


def test_audio_uses_entry_voice(conn, tmp_path):
    voices = []

    def spy(text, voice, speed, out_dir):
        voices.append(voice)
        return fake_synth(text, voice, speed, out_dir)
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x", voice_region="es-AR")
    run(conn, eid, tmp_path, synth_fn=spy)
    assert set(voices) == {"es-AR-ElenaNeural"}


def always(exc):
    """enrich_fn that raises the same exception for every model it is called with."""
    models = []

    def fn(*args, **kwargs):
        models.append(kwargs["model"])
        raise exc
    fn.models = models
    return fn


def test_rate_limit_on_all_models_keeps_pending_with_reason(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    outcome = run(conn, eid, tmp_path, enrich_fn=always(gemini.RateLimited("429")))
    assert outcome is Outcome.RETRY_LATER
    e = repo.get_entry(conn, eid)
    assert e.status == "pending"
    assert "retry automatically" in e.error_msg


def test_busy_model_falls_back_to_next_model(conn, tmp_path):
    calls = []

    def flaky(*args, model, **kwargs):
        calls.append(model)
        if len(calls) == 1:
            raise gemini.NetworkError("Gemini server error 503")
        return RESULT
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    settings = Settings(gemini_api_key="k", gemini_model="busy-model")
    assert run(conn, eid, tmp_path, enrich_fn=flaky, settings=settings) is Outcome.DONE
    assert calls == ["busy-model", gemini.FALLBACK_MODELS[0]]
    assert repo.get_entry(conn, eid).error_msg is None


def test_all_models_tried_once_each_in_order(conn, tmp_path):
    fn = always(gemini.NetworkError("off"))
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    run(conn, eid, tmp_path, enrich_fn=fn, settings=Settings(gemini_api_key="k", gemini_model="mine"))
    assert fn.models == ["mine", *gemini.FALLBACK_MODELS]


def test_unavailable_model_falls_back(conn, tmp_path):
    calls = []

    def retired(*args, model, **kwargs):
        calls.append(model)
        if model == "old-model":
            raise gemini.ModelUnavailable("404")
        return RESULT
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    settings = Settings(gemini_api_key="k", gemini_model="old-model")
    assert run(conn, eid, tmp_path, enrich_fn=retired, settings=settings) is Outcome.DONE


def test_missing_key_needs_key(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    outcome = run(conn, eid, tmp_path, enrich_fn=always(gemini.AuthError("no key")))
    assert outcome is Outcome.NEEDS_KEY
    e = repo.get_entry(conn, eid)
    assert e.status == "pending" and "Add a Gemini API key in Settings" in e.error_msg


def test_audio_is_generated_while_gemini_is_down(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="chévere", context_sentence="¡Qué chévere!")
    run(conn, eid, tmp_path, enrich_fn=always(gemini.NetworkError("503")))
    kinds = sorted((a.kind, a.speed) for a in repo.get_audio(conn, eid))
    assert kinds == [("context", "normal"), ("context", "slow"), ("term", "normal"), ("term", "slow")]


def test_audio_regenerated_when_gemini_picks_a_region(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    run(conn, eid, tmp_path, enrich_fn=always(gemini.NetworkError("503")))  # default voice audio
    voices = []

    def spy(text, voice, speed, out_dir):
        voices.append(voice)
        return fake_synth(text, voice, speed, out_dir)
    run(conn, eid, tmp_path, synth_fn=spy)  # Gemini now says region "Spain"
    assert set(voices) == {"es-ES-ElviraNeural"}
    assert len(repo.get_audio(conn, eid)) == 6


def test_invalid_once_then_ok(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    outcome = run(conn, eid, tmp_path, enrich_fn=sequence(gemini.InvalidResponse("bad"), RESULT))
    assert outcome is Outcome.DONE


def test_invalid_twice_marks_failed(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    outcome = run(conn, eid, tmp_path, enrich_fn=sequence(
        gemini.InvalidResponse("bad"), gemini.InvalidResponse("bad again")))
    assert outcome is Outcome.FAILED
    e = repo.get_entry(conn, eid)
    assert e.status == "failed" and "bad again" in e.error_msg


def test_failed_entry_is_not_reprocessed(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    repo.mark_failed(conn, eid, "x")
    assert run(conn, eid, tmp_path, enrich_fn=sequence()) is Outcome.FAILED


def test_transient_note_cleared_after_success(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    run(conn, eid, tmp_path, enrich_fn=always(gemini.NetworkError("503")))
    run(conn, eid, tmp_path)
    assert repo.get_entry(conn, eid).error_msg is None


def test_tts_failure_keeps_text_and_retries_audio_later(conn, tmp_path):
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    assert run(conn, eid, tmp_path, synth_fn=failing_synth) is Outcome.RETRY_LATER
    assert repo.get_entry(conn, eid).status == "enriched"
    assert repo.entries_needing_work(conn) == [eid]
    # next pass: Gemini must NOT be called again, audio gets filled
    assert run(conn, eid, tmp_path, enrich_fn=sequence()) is Outcome.DONE
    assert len(repo.get_audio(conn, eid)) == 6


def test_auto_tags_skip_neutral_and_missing_region():
    r = gemini.Enrichment("m", "", "Noun", "neutral", None, [("a", "b"), ("c", "d")])
    assert queue.auto_tags_for(r) == ["noun"]


def test_backoff_schedule():
    assert [queue.next_delay_seconds(i) for i in range(7)] == [60, 120, 240, 480, 960, 1800, 1800]


def test_audio_uses_per_language_voice_pref(conn, tmp_path):
    voices = []

    def spy(text, voice, speed, out_dir):
        voices.append(voice)
        return fake_synth(text, voice, speed, out_dir)
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="x")
    settings = Settings(gemini_api_key="k").with_voice_pref("es", "es-CL", "male")
    run(conn, eid, tmp_path, synth_fn=spy, settings=settings,
        enrich_fn=always(gemini.NetworkError("503")))
    assert set(voices) == {"es-CL-LorenzoNeural"}


def test_prompt_uses_entry_languages_not_settings(conn, tmp_path):
    seen = {}

    def spy(*args, target, native, **kwargs):
        seen["target"], seen["native"] = target.code, native.code
        return RESULT
    eid = repo.add_entry(conn, language="it", native_language="en", term="ciao")
    settings = Settings(gemini_api_key="k", native_language="pt-BR", target_language="es")
    run(conn, eid, tmp_path, enrich_fn=spy, settings=settings)
    assert seen == {"target": "it", "native": "en"}


def test_unsupported_target_language_fails(conn, tmp_path):
    eid = repo.add_entry(conn, language="xx", native_language="pt-BR", term="?")
    assert run(conn, eid, tmp_path, enrich_fn=sequence()) is Outcome.FAILED
    assert "Unsupported target language" in repo.get_entry(conn, eid).error_msg
