import importlib.util
from pathlib import Path

from immersionvault.enrichment.gemini import Enrichment
from immersionvault.languages import TARGETS

spec = importlib.util.spec_from_file_location(
    "check_enrichment", Path(__file__).parent.parent / "tools" / "check_enrichment.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_five_samples_per_target():
    assert set(check.SAMPLES) == set(TARGETS)
    assert all(len(v) == 5 for v in check.SAMPLES.values())


def test_report_shows_pair_term_and_fields():
    e = Enrichment(meaning="hello", grammar_notes="interj.", part_of_speech="interjection",
                   register="neutral", region=None, examples=[("Ciao!", "Hi!"), ("Ciao a tutti.", "Hi all.")])
    report = check.render_report([("it", "en", "ciao", "Ciao, come stai?", e, None),
                                  ("it", "en", "boh", "Boh, non lo so.", None, "HTTP 429")])
    assert "## Italian → English" in report
    assert "### ciao" in report and "hello" in report and "Ciao a tutti." in report
    assert "### boh" in report and "ERROR: HTTP 429" in report
