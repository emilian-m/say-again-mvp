"""Shared demo defaults. Explicit scenarios remain authoritative."""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Locale = Literal["en-US", "de-DE"]


@dataclass(frozen=True)
class Profile:
    language: str
    caller: str
    receptionist: str
    warmup: str


PROFILES = {
    "en-US": Profile("en", "en_US-norman-medium", "en_US-kristin-medium", "Ready."),
    "de-DE": Profile("de", "de_DE-thorsten-medium", "de_DE-kerstin-medium", "Bereit."),
}


def demo_scenario():
    locale = os.getenv("DEMO_LOCALE", "en-US")
    if locale not in PROFILES:
        raise ValueError(f"Unsupported demo locale: {locale}")
    return f"scenarios/{PROFILES[locale].language}_clear_formal.yaml"


def caller_voice(locale, override=None):
    voice = override or f"voices/{PROFILES[locale].caller}.onnx"
    config = Path(f"{voice}.json")
    if config.exists():
        code = json.loads(config.read_text(encoding="utf-8"))["language"]["code"]
        if code.replace("_", "-") != locale:
            raise ValueError(f"Caller voice {code} conflicts with {locale}")
    elif any(Path(voice).name == p.caller + ".onnx" and key != locale
             for key, p in PROFILES.items()):
        raise ValueError(f"Caller voice conflicts with {locale}")
    return voice


def check_sut(locale, metadata):
    if isinstance(metadata, dict):
        for key, expected in (("locale", locale), ("language", PROFILES[locale].language)):
            if key in metadata and metadata[key] != expected:
                raise ValueError(f"SUT {key} {metadata[key]} conflicts with scenario {locale}")
