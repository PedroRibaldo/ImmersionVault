"""Manual quality check of Gemini output per language pair. NOT run by pytest.

Usage (from the project root):
    .venv\\Scripts\\python tools\\check_enrichment.py --target it --native en --native pt-BR
Spends one Gemini call per sample (5 per target x native pair) after asking for confirmation.
Writes check-enrichment-<date>.md in the current folder for a human to read.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from immersionvault import config, paths  # noqa: E402
from immersionvault.enrichment import gemini  # noqa: E402
from immersionvault.languages import (  # noqa: E402
    NATIVES, TARGETS, native_name, target_name, valid_pair,
)

SAMPLES: dict[str, list[tuple[str, str]]] = {
    "es": [("chévere", "¡Qué chévere tu casa!"), ("echar de menos", "Te echo de menos."),
           ("vale", "Vale, nos vemos mañana."), ("tener ganas", "Tengo ganas de verte."),
           ("guay", "Esa película es muy guay.")],
    "en": [("give up", "Don't give up now."), ("gonna", "I'm gonna call her later."),
           ("knackered", "I'm absolutely knackered."),
           ("break the ice", "He told a joke to break the ice."),
           ("though", "It was cold. Nice day, though.")],
    "it": [("boh", "Boh, non lo so."), ("magari", "Magari fosse vero!"),
           ("dai", "Dai, andiamo!"), ("avere voglia di", "Ho voglia di un gelato."),
           ("l'acqua", "Mi passi l'acqua?")],
}

# (target code, native code, term, sentence, enrichment or None, error or None)
Result = tuple[str, str, str, str, "gemini.Enrichment | None", "str | None"]


def render_report(results: list[Result]) -> str:
    lines = [f"# Enrichment check · {date.today().isoformat()}", ""]
    current = None
    for target_code, native_code, term, sentence, enrichment, error in results:
        pair = (target_code, native_code)
        if pair != current:
            lines += [f"## {target_name(target_code)} → {native_name(native_code)}", ""]
            current = pair
        lines += [f"### {term}", f"> {sentence}", ""]
        if error:
            lines += [f"ERROR: {error}", ""]
            continue
        lines += [
            f"- **Meaning:** {enrichment.meaning}",
            f"- **Grammar:** {enrichment.grammar_notes}",
            f"- **POS / register / region:** {enrichment.part_of_speech} / "
            f"{enrichment.register} / {enrichment.region or '-'}",
        ]
        lines += [f"- *{s}* - {t}" for s, t in enrichment.examples]
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", action="append", required=True, choices=list(TARGETS))
    parser.add_argument("--native", action="append", required=True, choices=list(NATIVES))
    args = parser.parse_args(argv)
    pairs = [(t, n) for t in args.target for n in args.native if valid_pair(n, t)]
    calls = sum(len(SAMPLES[t]) for t, _ in pairs)
    settings = config.load_settings(paths.settings_path(paths.data_dir()))
    if not settings.gemini_api_key:
        print("No Gemini API key in settings.json.")
        return 1
    if input(f"This makes {calls} Gemini calls. Continue? [y/N] ").strip().lower() != "y":
        return 0
    results: list[Result] = []
    for t, n in pairs:
        for term, sentence in SAMPLES[t]:
            try:
                e = gemini.enrich(term, sentence, api_key=settings.gemini_api_key,
                                  model=settings.gemini_model, target=TARGETS[t], native=NATIVES[n])
                results.append((t, n, term, sentence, e, None))
            except gemini.GeminiError as exc:
                results.append((t, n, term, sentence, None, str(exc)))
    out = Path(f"check-enrichment-{date.today().isoformat()}.md")
    out.write_text(render_report(results), encoding="utf-8")
    print(f"Wrote {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
