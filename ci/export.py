"""Export only the single synthetic call. Runs offline inside the evaluator image."""
from datetime import datetime
import json
import math
import struct
from pathlib import Path
import re
import wave

from sayagain.models import EvalReport

RUN = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{10}")
PRIVATE = re.compile(
    r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.|gh[pousr]_|github_pat_|sk-)[^\s]+"
    r"|\b[\w.+-]+@[\w.-]+|\b(?:bearer\s+|(?:token|password|api[_-]?key)\s*[:=]\s*)\S+"
)


def clean(text):
    return PRIVATE.sub("[redacted]", text) if text else text


def read_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4 * 1024**2:
        raise ValueError("Invalid input file")
    return json.loads(path.read_bytes())


def audio(path, destination):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024**2:
        return False
    try:
        with wave.open(str(path), "rb") as source:
            rate = source.getframerate()
            if (source.getnchannels(), source.getsampwidth(), rate) not in (
                    (1, 2, 16000), (1, 2, 22050)):
                return False
            # FFmpeg's piped output can have an unknown frame count.
            frames = source.getnframes()
            pcm = source.readframes(min(frames, 4 * 1024**2))
            if not pcm or len(pcm) % 2 or frames not in (len(pcm) // 2, 0xffffffff // 2):
                return False
    except (OSError, EOFError, wave.Error, ValueError, RuntimeError, struct.error):
        return False
    with wave.open(str(destination), "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", ""))
        target.writeframes(pcm)
    return True


def export_preparation(raw, destination):
    for path in raw.glob("preparation-*.json"):
        try:
            prep = read_json(path)
            if prep["stage"] not in ("startup", "caller_speech", "ollama", "sut", "finished") or (
                    prep["status"] not in ("running", "error", "ready")):
                raise ValueError("Invalid preparation state")
            result = {key: prep[key] for key in ("stage", "status")}
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            result = {"status": "unavailable", "reason": "invalid_preparation"}
        (destination / "preparation.json").write_text(json.dumps(result))


def validate_metadata(report):
    if (report.status not in {"running", "completed", "interrupted", "timeout",
                              "evaluation_timeout", "evaluation_error", "caller_error",
                              "execution_error"}
            or report.stage not in {"startup", "connection", "caller", "tts", "encode", "send",
                                    "response", "decode", "conversation", "judge", "finished"}
            or report.termination_reason not in {None, "caller_done", "turn_limit", "exchange_limit",
                                                 "correction_loop", "timeout",
                                                 "error", "interrupted"}):
        raise ValueError("Invalid execution metadata")
    for value in (report.started_at, report.ended_at):
        if value is not None:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                                r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", value):
                raise ValueError("Invalid execution timestamp")
            datetime.fromisoformat(value)
    for version in (report.caller_prompt_version, report.judge_prompt_version):
        if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){0,2}", version):
            raise ValueError("Invalid prompt version")
    turns = report.transcript.turns
    if len(turns) > 24 or any(t.id != f"t{i:03d}" or not math.isfinite(t.timestamp_ms)
                              for i, t in enumerate(turns, 1)):
        raise ValueError("Invalid turn metadata")
    bot_ids = {t.id for t in turns if t.speaker == "bot"}
    metrics = report.metrics
    if metrics.appointment_corrections:
        pairs = {(a.id, b.id) for a, b in zip(turns, turns[1:])
                 if a.speaker == "caller" and b.speaker == "bot"}
        if any((event.caller_turn_id, event.reply_turn_id) not in pairs
               for event in metrics.appointment_corrections.attempts):
            raise ValueError("Invalid correction evidence")
    slot = metrics.slot_check
    if (slot.get("status") not in ("matched", "unknown", "contradicted", "unavailable")
            or ("turn_id" in slot and slot["turn_id"] not in bot_ids)
            or not set(metrics.task_completion_turn_ids) <= bot_ids):
        raise ValueError("Invalid evidence metadata")


def export(raw, destination):
    """Keep the standalone feasibility workflow restricted to its original scenarios."""
    return _export(raw, destination, (None, "de_clear_formal_reschedule", "en_clear_formal_reschedule"))


def _export(raw, destination, scenarios, *, measured_only=False):
    export_preparation(raw, destination)
    runs = [p for p in raw.iterdir() if RUN.fullmatch(p.name) and not p.is_symlink()
            and p.is_dir()]
    if len(runs) != 1:
        raise ValueError("Expected one evaluation")
    run, = runs
    data = read_json(run / "evaluation.json")
    if data.get("schema_version") != 2 or data.get("run_id") != run.name:
        raise ValueError("Unexpected report")
    report = EvalReport.model_validate(data, strict=True)
    if measured_only and "scripted_demo" in report.configuration:
        raise ValueError("Unexpected scripted input")
    if report.scenario_name not in scenarios:
        raise ValueError("Unexpected scenario")
    validate_metadata(report)
    report.run_directory = "."
    report.error = None
    # EvalReport restricts error_code to fixed diagnostics, including on raw input.
    if report.status != "caller_error":
        report.error_code = None
    report.configuration = {}
    report.warnings = []
    report.model_statistics = {key: value for key, value in report.model_statistics.items()
                               if key in ("requests", "first_attempt_failures", "repairs",
                                          "unrepaired_requests") and type(value) is int}
    metrics = report.metrics
    metrics.slot_check = {key: clean(value) for key, value in metrics.slot_check.items()
                          if key in ("status", "turn_id") and isinstance(value, str)}
    metrics.task_completion_evidence = [clean(x) for x in metrics.task_completion_evidence]
    if metrics.misunderstood_responses:
        metrics.misunderstood_responses = [clean(x) for x in metrics.misunderstood_responses]
    turns = report.transcript.turns
    withheld = set()
    for turn in turns:
        for field in ("text", "tts_input_text", "sut_transcription"):
            original = getattr(turn, field)
            filtered = clean(original)
            if filtered != original:
                withheld.add(turn.id)
                setattr(turn, field, filtered)
    missing = 0
    for i, turn in enumerate(turns):
        if turn.id in withheld:
            turn.audio_file = None
            continue
        role = "caller" if turn.speaker == "caller" else "sut"
        expected = f"turn{i // 2:02d}_{role}.wav"
        if turn.audio_file != expected or not audio(run / expected, destination / expected):
            turn.audio_file = None
            missing += 1
    if withheld:
        report.warnings.append(f"Audio withheld after redaction for {', '.join(sorted(withheld))}")
    if missing:
        report.warnings.append(f"{missing} turns without exportable audio")
    (destination / "evaluation.json").write_text(report.model_dump_json(indent=2))
    return report.status == "completed" and bool(turns) and not missing and not withheld


if __name__ == "__main__":
    try:
        complete = export(Path("/raw"), Path("/export"))
    except Exception:
        raise SystemExit("No valid single-call report available for export") from None
    if not complete:
        raise SystemExit("Incomplete execution or missing audio. See exported diagnostics.")
