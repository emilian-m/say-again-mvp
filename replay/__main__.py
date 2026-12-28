"""Offline schema-v2 conversation replay. Run with python -m replay."""
import argparse
import base64
import io
import json
import math
import re
import struct
import wave
from pathlib import Path

from sayagain.models import EvalReport

MAX_AUDIO = 32 * 1024 * 1024


def clip(directory, name, budget):
    # Only direct run-local files, never URLs, absolute paths or symlinks.
    if not name or not re.fullmatch(r"[a-zA-Z0-9_-]+\.wav", name):
        return None
    path = directory / name
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > budget:
            return None
        with wave.open(str(path), "rb") as source:
            frames, rate = source.getnframes(), source.getframerate()
            if (source.getnchannels() != 1 or source.getsampwidth() != 2
                    or not 8000 <= rate <= 48000 or not frames):
                return None
            # FFmpeg writing to pipe:1 uses 0xffffffff for unknown chunk sizes.
            if frames == 0xffffffff // 2:
                pcm = source.readframes(budget // 2)
                frames = len(pcm) // 2
            elif frames <= budget // 2:
                pcm = source.readframes(frames)
            else:
                return None
            if not frames or len(pcm) != frames * 2:
                return None
    except (OSError, EOFError, wave.Error, struct.error, ValueError, RuntimeError):
        return None

    # Rebuild the WAV so ancillary metadata never enters the replay.
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as target:
        target.setparams((1, 2, rate, frames, "NONE", ""))
        target.writeframes(pcm)
    samples = memoryview(pcm).cast("h")
    step = math.ceil(frames / 80)
    peaks = [max(map(abs, samples[i:i+step])) for i in range(0, frames, step)]
    return dict(duration=frames / rate, peaks=peaks,
                audio=base64.b64encode(buffer.getvalue()).decode("ascii")), len(pcm)


def read_report(directory):
    path = directory / "evaluation.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Invalid or oversized report")
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict) or raw.get("schema_version") != 2:
        raise ValueError("Expected schema v2")
    return EvalReport.model_validate(raw, strict=True)


def timeline(directory, demo=False, *, synthetic=False):
    return build_timeline(directory, read_report(directory), demo, synthetic)


def is_scripted(report):
    # Older local fixtures predate the explicit provenance field.
    return report.configuration.get("scripted_demo") is True or (
        report.run_id == "fictional-demo" and
        report.caller_prompt_version == report.judge_prompt_version == "demo")


def has_task_evidence(report):
    def substantive(text):
        return bool(re.sub(r"\[redacted\]", "", text, flags=re.I).strip())

    cited = set(report.metrics.task_completion_turn_ids)
    turns = report.transcript.turns
    bot_ids = {t.id for t in turns if t.speaker == "bot" and substantive(t.text)}
    return (bool(cited) and cited <= bot_ids
            and len({t.id for t in turns}) == len(turns)
            and any(substantive(x) for x in report.metrics.task_completion_evidence))


def build_timeline(directory, report, demo=False, synthetic=False):
    demo = demo or is_scripted(report)
    turns = []
    elapsed, remaining = 0.0, MAX_AUDIO
    for event in report.transcript.turns:
        if not math.isfinite(event.timestamp_ms) or len(turns) >= 500:
            raise ValueError("Invalid timestamp or too many turns")
        turn = event.model_dump(include={"id", "speaker", "text", "timestamp_ms", "state",
                                         "tts_input_text"})
        turn.update(start=elapsed, duration=0)
        result = clip(directory, event.audio_file, remaining)
        if result:
            data, size = result
            remaining -= size
            turn.update(data)
            elapsed += data["duration"]
        turns.append(turn)
    assessed = not demo and report.status == "completed" and not report.error and has_task_evidence(report)
    locale = report.configuration.get("locale")
    if locale not in ("en-US", "de-DE"):
        locale = "de-DE" if demo or (report.scenario_name or "").startswith("de_") else "en-US"
    return dict(locale=locale, title=report.scenario_name or "Conversation replay", demo=demo, synthetic=synthetic or demo,
                status=report.status, outcome=report.metrics.task_completion_status if assessed else None,
                turns=turns, duration=elapsed)


# Apply the saved palette before parsing styles or painting the offline page.
THEME_INIT = """<script>
try {
  document.documentElement.classList.toggle("dark", localStorage.theme === "dark");
} catch { /* Storage can be disabled on file URLs. */ }
</script>"""


def render(data):
    payload = json.dumps(data, allow_nan=False).replace("<", r"\u003c")
    template = Path(__file__).with_name("player.html").read_text(encoding="utf-8")
    theme = Path(__file__).resolve().parents[1] / "dashboard/src/theme.css"
    return (template.replace("<!-- THEME_INIT -->", THEME_INIT)
            .replace("/* THEME_CSS */", theme.read_text(encoding="utf-8"))
            .replace("__REPORT__", payload))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Run directory containing evaluation.json")
    parser.add_argument("--output", type=Path, default=Path("replay.html"))
    parser.add_argument("--demo", action="store_true", help="Mark fictional demonstration data")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Choose an HTML output file")
    try:
        page = render(timeline(args.directory, args.demo))
        with args.output.open("x", encoding="utf-8") as file:
            file.write(page)
    except (OSError, ValueError, RecursionError):
        parser.error("Check the schema v2 report and choose a new writable output path")


if __name__ == "__main__":
    main()
