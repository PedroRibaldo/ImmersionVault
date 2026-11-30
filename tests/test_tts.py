from pathlib import Path

import pytest

from immersionvault.db import repo
from immersionvault.enrichment import tts


class FakeCommunicate:
    calls = []
    fail = False

    def __init__(self, text, voice, rate="+0%"):
        FakeCommunicate.calls.append((text, voice, rate))
        self.text = text

    async def save(self, path):
        if FakeCommunicate.fail:
            raise RuntimeError("service unavailable")
        Path(path).write_bytes(b"ID3" + self.text.encode())


@pytest.fixture(autouse=True)
def reset_fake():
    FakeCommunicate.calls = []
    FakeCommunicate.fail = False


def test_filename_is_deterministic_and_varies_by_speed_and_voice():
    a = tts.audio_filename("hola", "es-MX-DaliaNeural", "normal")
    assert a == tts.audio_filename("hola", "es-MX-DaliaNeural", "normal")
    assert a.endswith(".mp3") and len(a) == 44
    assert a != tts.audio_filename("hola", "es-MX-DaliaNeural", "slow")
    assert a != tts.audio_filename("hola", "es-ES-ElviraNeural", "normal")


def test_synthesize_writes_file_with_slow_rate(tmp_path):
    p = tts.synthesize("hola", "v", "slow", tmp_path, communicate_cls=FakeCommunicate)
    assert p.exists() and p.parent == tmp_path
    assert FakeCommunicate.calls == [("hola", "v", "-25%")]


def test_synthesize_uses_cache(tmp_path):
    tts.synthesize("hola", "v", "normal", tmp_path, communicate_cls=FakeCommunicate)
    tts.synthesize("hola", "v", "normal", tmp_path, communicate_cls=FakeCommunicate)
    assert len(FakeCommunicate.calls) == 1


def test_synthesize_failure_raises_and_leaves_no_partial_file(tmp_path):
    FakeCommunicate.fail = True
    with pytest.raises(tts.TtsError):
        tts.synthesize("hola", "v", "normal", tmp_path, communicate_cls=FakeCommunicate)
    assert list(tmp_path.iterdir()) == []


def test_audio_targets(conn):
    from datetime import date
    eid = repo.add_entry(conn, language="es", native_language="pt-BR", term="hola", context_sentence="Hola, Juan.")
    repo.apply_enrichment(conn, eid, meaning_native="m", grammar_notes="",
                          examples=[("Uno.", "a"), ("  ", "b")], auto_tags=[],
                          voice_region_if_unset=None, today=date(2026, 12, 1))
    e = repo.get_entry(conn, eid)
    targets = tts.audio_targets(e)
    assert [(t.kind, t.text) for t in targets] == [
        ("term", "hola"), ("context", "Hola, Juan."), ("example", "Uno.")]
    assert targets[2].ref_id == e.examples[0].id


def test_cleanup_orphans(tmp_path):
    (tmp_path / "keep.mp3").write_bytes(b"x")
    (tmp_path / "drop.mp3").write_bytes(b"x")
    (tmp_path / "other.txt").write_bytes(b"x")
    assert tts.cleanup_orphans(tmp_path, {"keep.mp3"}) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["keep.mp3", "other.txt"]


def test_cleanup_orphans_missing_dir(tmp_path):
    assert tts.cleanup_orphans(tmp_path / "nope", set()) == 0
