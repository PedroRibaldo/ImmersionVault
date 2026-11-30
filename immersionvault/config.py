"""User settings persisted as settings.json in the data folder."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    hotkey: str = "Ctrl+Shift+Space"
    voice_prefs: dict[str, dict[str, str]] = field(default_factory=dict)
    native_language: str = "pt-BR"
    target_language: str = "es"
    last_source: str = ""

    def voice_pref(self, language: str) -> tuple[str | None, str]:
        """(preferred region or None, gender) for a target language."""
        pref = self.voice_prefs.get(language) or {}
        return pref.get("region"), pref.get("gender", "female")

    def with_voice_pref(self, language: str, region: str | None, gender: str) -> "Settings":
        prefs = {**self.voice_prefs, language: {"region": region, "gender": gender}}
        return replace(self, voice_prefs=prefs)


def _upgrade(raw: dict) -> dict:
    """Map fields from older settings.json files onto the current shape."""
    raw = dict(raw)
    legacy_region = raw.pop("default_voice_region", None)
    legacy_gender = raw.pop("default_voice_gender", None)
    if (legacy_region or legacy_gender) and "voice_prefs" not in raw:
        raw["voice_prefs"] = {"es": {"region": legacy_region or "es-MX",
                                     "gender": legacy_gender or "female"}}
    prefs = raw.get("voice_prefs")
    if prefs is not None and not (
        isinstance(prefs, dict) and all(isinstance(v, dict) for v in prefs.values())
    ):
        raw.pop("voice_prefs")
    return raw


def load_settings(path: Path) -> Settings:
    if not path.exists():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    if not isinstance(raw, dict):
        return Settings()
    raw = _upgrade(raw)
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in raw.items() if k in known})


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
