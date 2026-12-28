"""Explicit preparation, bounded sequential batches and opt-in offline audio checks."""

import asyncio
import io
import json
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
import httpx
from websockets.asyncio.client import connect
from sayagain.artifacts import atomic_json, redact_urls
from sayagain.audio_codec import wav_to_opus, opus_to_wav
from sayagain.locales import PROFILES, caller_voice, check_sut
from sayagain.models import CallerScript, EvalReport
from sayagain.runner import run_scenario, RunFailure
from sayagain.scenario import load_scenario
from sayagain.speech import PiperSpeechSynthesizer


async def prepare(scenario_path, endpoint, model, voice, sut_endpoint, output_dir):
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / ("preparation-" + uuid.uuid4().hex[:10] + ".json")
    report = {
        "status": "running",
        "stage": "startup",
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_json(path, report)
    try:
        async with asyncio.timeout(240):
            scenario = load_scenario(scenario_path)
            voice = caller_voice(scenario.locale, voice)
            report.update(locale=scenario.locale, caller_voice=voice)
            report["stage"] = "caller_speech"
            atomic_json(path, report)
            utterance = (
                await PiperSpeechSynthesizer(voice).synthesize(
                    scenario, CallerScript(utterances=[PROFILES[scenario.locale].warmup])
                )
            )[0]
            decoded = await opus_to_wav(await wav_to_opus(utterance.audio))
            with wave.open(io.BytesIO(decoded), "rb") as wav:
                if wav.getframerate() != 16000:
                    raise ValueError("Codec output must be 16kHz")
            report["stage"] = "ollama"
            atomic_json(path, report)
            async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
                result = await client.post(
                    endpoint.rstrip("/") + "/api/generate",
                    json={"model": model, "prompt": "", "stream": False, "keep_alive": "5m"},
                )
                result.raise_for_status()
                report["ollama"] = result.json()
            report["stage"] = "sut"
            atomic_json(path, report)
            async with connect(
                sut_endpoint, open_timeout=15, close_timeout=2, max_size=16 * 1024 * 1024
            ) as ws:
                await ws.send(json.dumps({"type": "session.prepare"}))
                result = json.loads(await asyncio.wait_for(ws.recv(), 180))
                if result.get("type") != "session.ready":
                    raise RuntimeError(result)
                report["sut"] = result.get("metadata")
                check_sut(scenario.locale, report["sut"])
        report.update(status="ready", stage="finished")
        return report
    except BaseException as error:
        report.update(status="error", error=redact_urls(str(error)) or type(error).__name__)
        raise
    finally:
        report["ended_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(path, report)
        print(f"Preparation evidence: {path.resolve()}", flush=True)


def _batch_entry(report):
    return {
        "run_id": report.run_id,
        "scenario": report.scenario_name,
        "directory": report.run_id,
        "status": report.status,
        "task": report.metrics.task_completion_status,
        "llm_task": report.metrics.llm_task_completion_status,
        "slot_check": report.metrics.slot_check,
        "iterations": report.metrics.iteration_count,
        "total_duration_ms": report.metrics.total_duration_ms,
        "model_statistics": report.model_statistics,
        "error": report.error,
    }


async def batch(scenarios, repeats, endpoint, model, voice, sut_endpoint, output_dir):
    if repeats < 1 or not scenarios:
        raise ValueError("At least one scenario and repeat required")
    root = Path(output_dir).resolve() / (
        "batch-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    )
    root.mkdir(parents=True, exist_ok=False)
    summary = {
        "schema_version": 1,
        "status": "running",
        "planned_runs": len(scenarios) * repeats,
        "runs": [],
    }
    print(f"Batch directory: {root}", flush=True)
    atomic_json(root / "batch.json", summary)
    try:
        for repeat in range(repeats):
            for scenario in scenarios:
                print(
                    f"Run {len(summary['runs']) + 1}/{summary['planned_runs']}: {scenario}",
                    flush=True,
                )
                try:
                    report = await run_scenario(
                        scenario, endpoint, sut_endpoint, model, voice, root
                    )
                except RunFailure as error:
                    report = error.report
                summary["runs"].append(_batch_entry(report))
                atomic_json(root / "batch.json", summary)
        summary["status"] = "completed"
    except BaseException:
        summary["status"] = "interrupted"
        recorded = {entry["run_id"] for entry in summary["runs"]}
        for path in sorted(root.glob("*/evaluation.json")):
            report = EvalReport.model_validate_json(path.read_text())
            if report.run_id not in recorded:
                summary["runs"].append(_batch_entry(report))
        raise
    finally:
        summary["valid_judgments"] = sum(
            x["status"] == "completed" and x["task"] is not None for x in summary["runs"]
        )
        summary["execution_failures"] = sum(x["status"] != "completed" for x in summary["runs"])
        summary["first_attempt_failures"] = sum(
            x["model_statistics"].get("first_attempt_failures", 0) for x in summary["runs"]
        )
        summary["schema_repairs"] = sum(
            x["model_statistics"].get("repairs", 0) for x in summary["runs"]
        )
        summary["contradictions"] = sum(
            x["slot_check"].get("status") == "contradicted" for x in summary["runs"]
        )
        summary["effective_completed"] = sum(x["task"] == "completed" for x in summary["runs"])
        atomic_json(root / "batch.json", summary)
    return root, summary


def audio_check(root, model="base", locale=None):
    # Optional dependency: install the audio extra; normal tests never download weights.
    import numpy as np
    from faster_whisper import WhisperModel

    root = Path(root)
    whisper = WhisperModel(model, device="cpu", compute_type="float32", local_files_only=True)
    results = []
    for path in sorted(root.rglob("turn*_*.wav")):
        with wave.open(str(path), "rb") as wav:
            rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
            data = wav.readframes(path.stat().st_size // (width * channels))
        samples = np.frombuffer(data, dtype="<i2").astype(float) if width == 2 else None
        snapshot = path.parent / "scenario.json"
        selected = locale or "de-DE"
        if snapshot.exists():
            recorded = json.loads(snapshot.read_text(encoding="utf-8")).get("locale")
            if locale and recorded and locale != recorded:
                raise ValueError(f"Audio locale {locale} conflicts with recorded {recorded}")
            selected = recorded or selected
        if selected not in PROFILES:
            raise ValueError(f"Unsupported audio locale: {selected}")
        segments, _ = whisper.transcribe(str(path), language=PROFILES[selected].language)
        results.append(
            {
                "file": str(path.relative_to(root)),
                "locale": selected,
                "sample_rate": rate,
                "channels": channels,
                "duration_seconds": len(data) / (width * channels * rate),
                "rms": float(np.sqrt(np.mean(samples**2))) / 32768
                if samples is not None and samples.size
                else None,
                "transcription": "".join(s.text for s in segments).strip(),
            }
        )
    atomic_json(
        root / "audio-checks.json",
        {"model": model, "compute_type": "float32", "human_listening": False, "files": results},
    )
    return results
