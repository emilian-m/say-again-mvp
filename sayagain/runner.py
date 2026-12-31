"""Run lifecycle: allocate, checkpoint every turn, judge, finalize every handled exit."""

import asyncio
import base64
import json
import logging
import time
import os
from importlib.metadata import version
from pathlib import Path
from sayagain.agents import OllamaCallerAgent, OllamaJudgeAgent
from sayagain.artifacts import RunArtifacts, atomic_json, sanitize_endpoint
from sayagain.appointments import slot_check
from sayagain.corrections import CorrectionTracker
from sayagain.audio_codec import opus_to_wav, wav_to_opus
from sayagain.models import CallResult, CallTranscript, CallerScript, TurnEvent
from sayagain.ollama_client import ModelValidationExhausted
from sayagain.runtime import deadline, seconds, remaining
from sayagain.locales import caller_voice, check_sut
from sayagain.scenario import load_scenario, screen_scenario
from sayagain.speech import PiperSpeechSynthesizer
from websockets.asyncio.client import connect

logger = logging.getLogger(__name__)


class ConversationTimeoutError(RuntimeError):
    def __init__(self, seconds, transcript):
        super().__init__(f"Conversation timed out after {seconds:.1f} seconds")
        self.transcript = transcript


class RunFailure(RuntimeError):
    def __init__(self, report):
        super().__init__(
            f"{report.stage}: {report.error}; report: {report.run_directory}/evaluation.json"
        )
        self.report = report


def _parse_websocket_response(raw_response):
    response = json.loads(raw_response)
    if not isinstance(response, dict):
        raise RuntimeError("SUT response must be an object")
    if response.get("type") in ("error", "audio.error"):
        raise RuntimeError(response.get("message", "SUT error"))
    if response.get("type") != "audio.output" or response.get("codec") != "opus":
        raise RuntimeError("Expected audio.output with Opus audio")
    if not isinstance(response.get("response"), str) or not response["response"].strip():
        raise RuntimeError("SUT response text required")
    audio = base64.b64decode(response.get("audio_bytes", ""), validate=True)
    if not audio.startswith(b"OggS") or b"OpusHead" not in audio[:256]:
        raise RuntimeError("Invalid Ogg Opus audio")
    return response


async def run_call(scenario, caller, synthesizer, output_dir=None, artifacts=None):
    transcript = artifacts.report.transcript if artifacts else CallTranscript()
    started = time.monotonic()
    limit = seconds("CALL_TIMEOUT_SECONDS", 300)
    token = deadline.set(started + limit)
    reason = "exchange_limit"
    corrections = CorrectionTracker(scenario) if scenario.appointment else None

    log_transcripts = os.getenv("SAYAGAIN_LOG_TRANSCRIPTS") == "1"

    def checkpoint(stage):
        if artifacts:
            artifacts.report.stage = stage
            artifacts.checkpoint()

    try:
        call_deadline = asyncio.timeout(limit)
        async with call_deadline:
            checkpoint("connection")
            async with connect(
                scenario.sut.endpoint,
                max_size=16 * 1024 * 1024,
                ping_interval=None,
                open_timeout=remaining(15),
                close_timeout=2,
            ) as ws:
                for n in range(scenario.caller.behaviors.max_turns):
                    checkpoint("caller")
                    phrase = await caller.next_utterance(scenario, transcript)
                    if phrase is None:
                        if not transcript.turns:
                            raise ValueError("Caller ended before first turn")
                        reason = "caller_done"
                        break
                    turn = TurnEvent(
                        id=f"t{len(transcript.turns) + 1:03d}",
                        speaker="caller",
                        text=phrase,
                        timestamp_ms=(time.monotonic() - started) * 1000,
                        state="generated",
                    )
                    transcript.turns.append(turn)
                    checkpoint("tts")
                    utterances = await synthesizer.synthesize(
                        scenario, CallerScript(utterances=[phrase])
                    )
                    if (
                        len(utterances) != 1
                        or utterances[0].text != phrase
                        or utterances[0].media_type != "audio/wav"
                        or not utterances[0].audio
                    ):
                        raise ValueError(
                            "TTS must return one nonempty WAV matching the caller phrase"
                        )
                    utterance = utterances[0]
                    turn.tts_input_text = utterance.tts_input_text or phrase
                    if output_dir:
                        turn.audio_file = f"turn{n:02d}_caller.wav"
                        (Path(output_dir) / turn.audio_file).write_bytes(utterance.audio)
                    checkpoint("encode")
                    audio = await wav_to_opus(utterance.audio)
                    checkpoint("send")
                    await ws.send(
                        json.dumps(
                            {
                                "type": "audio.input",
                                "codec": "opus",
                                "audio_bytes": base64.b64encode(audio).decode(),
                            }
                        )
                    )
                    turn.state = "sent"
                    if log_transcripts:
                        logger.info("Client said: %r", phrase)
                    checkpoint("response")
                    raw = await asyncio.wait_for(
                        ws.recv(), remaining(seconds("RESPONSE_TIMEOUT_SECONDS", 120))
                    )
                    if artifacts:
                        atomic_json(
                            artifacts.directory / f"turn{n:02d}_sut-response.json",
                            {
                                "raw_response": raw.decode(errors="replace")
                                if isinstance(raw, bytes)
                                else raw
                            },
                        )
                    response = _parse_websocket_response(raw)
                    turn.sut_transcription = response.get("transcription")
                    check_sut(scenario.locale, response.get("metadata"))
                    if artifacts and isinstance(response.get("metadata"), dict):
                        artifacts.report.configuration["sut"] = response["metadata"]
                    bot = TurnEvent(
                        id=f"t{len(transcript.turns) + 1:03d}",
                        speaker="bot",
                        text=response["response"],
                        timestamp_ms=(time.monotonic() - started) * 1000,
                    )
                    transcript.turns.append(bot)
                    checkpoint("decode")
                    wav = await opus_to_wav(base64.b64decode(response["audio_bytes"]))
                    if output_dir:
                        bot.audio_file = f"turn{n:02d}_sut.wav"
                        (Path(output_dir) / bot.audio_file).write_bytes(wav)
                    if log_transcripts:
                        logger.info("SUT said: %r", bot.text)
                    if corrections:
                        if corrections.observe(turn, bot):
                            reason = "correction_loop"
                        if artifacts:
                            artifacts.report.metrics.appointment_corrections = corrections.evidence
                    checkpoint("conversation")
                    if reason == "correction_loop":
                        break
        if artifacts:
            artifacts.report.termination_reason = reason
        return CallResult(
            transcript=transcript,
            termination_reason=reason,
            duration_ms=(time.monotonic() - started) * 1000,
        )
    except TimeoutError as error:
        if artifacts:
            artifacts.report.termination_reason = "timeout"
        if call_deadline.expired():
            raise ConversationTimeoutError(limit, transcript) from error
        if str(error):
            raise
        stage = artifacts.report.stage if artifacts else "conversation operation"
        raise TimeoutError(f"{stage} deadline exceeded") from error
    finally:
        if artifacts:
            artifacts.report.metrics.duration_ms = (time.monotonic() - started) * 1000
            artifacts.checkpoint()
        deadline.reset(token)


async def run_scenario(
    scenario_path,
    ollama_endpoint,
    sut_endpoint=None,
    model="qwen2.5:7b",
    piper_voice=None,
    output_dir="results",
):
    artifacts = RunArtifacts(
        output_dir,
        {
            "scenario_path": str(scenario_path),
            "ollama_endpoint": ollama_endpoint,
            "model": model,
            "caller_voice": piper_voice,
            "sut": None,
            "call_timeout_seconds": None,
            "judge_timeout_seconds": None,
        },
    )
    report = artifacts.report
    try:
        report.configuration["evaluator_revision"] = os.environ.get("SOURCE_REVISION", "unknown")
        report.configuration["packages"] = {
            name: version(name) for name in ["piper-tts", "httpx", "websockets", "pydantic"]
        }
        report.configuration["generation"] = {
            "caller_tokens": 100,
            "judge_tokens": 400,
            "temperature": 0,
        }
        report.configuration["call_timeout_seconds"] = seconds("CALL_TIMEOUT_SECONDS", 300)
        report.configuration["judge_timeout_seconds"] = seconds("JUDGE_TIMEOUT_SECONDS", 120)
        scenario = load_scenario(scenario_path)
        piper_voice = caller_voice(scenario.locale, piper_voice)
        report.configuration.update(locale=scenario.locale, caller_voice=piper_voice)
        if sut_endpoint:
            scenario.sut.endpoint = sut_endpoint
        report.scenario_name = scenario.name
        snapshot = scenario.model_dump(mode="json")
        snapshot["sut"]["endpoint"] = sanitize_endpoint(scenario.sut.endpoint)
        report.configuration["sut_endpoint"] = snapshot["sut"]["endpoint"]
        atomic_json(artifacts.directory / "scenario.json", snapshot)
        report.warnings = screen_scenario(scenario)
        caller = OllamaCallerAgent(ollama_endpoint, model, artifacts.directory / "models")
        judge = OllamaJudgeAgent(ollama_endpoint, model, artifacts.directory / "models")
        synthesizer = PiperSpeechSynthesizer(piper_voice)
        await run_call(scenario, caller, synthesizer, artifacts.directory, artifacts)
        report.stage = "judge"
        artifacts.checkpoint()
        started = time.monotonic()
        limit = seconds("JUDGE_TIMEOUT_SECONDS", 120)
        token = deadline.set(started + limit)
        try:
            async with asyncio.timeout(limit):
                result = await judge.evaluate(scenario, report.transcript)
        finally:
            report.metrics.judge_duration_ms = (time.monotonic() - started) * 1000
            deadline.reset(token)
        report.metrics.task_completion_status = result.task_completion_status
        report.metrics.llm_task_completion_status = result.task_completion_status
        by_id = {t.id: t.text for t in report.transcript.turns}
        report.metrics.task_completion_turn_ids = result.task_completion_turn_ids
        report.metrics.task_completion_evidence = [
            by_id[i] for i in result.task_completion_turn_ids
        ]
        report.metrics.misunderstood_responses = [by_id[i] for i in result.misunderstood_turn_ids]
        report.metrics.misunderstood_phrase_count = len(result.misunderstood_turn_ids)
        report.metrics.slot_check = slot_check(
            scenario, report.transcript, result.task_completion_turn_ids
        )
        if report.metrics.slot_check["status"] == "contradicted":
            report.metrics.task_completion_status = "failed"
        elif (
            scenario.appointment
            and result.task_completion_status == "completed"
            and report.metrics.slot_check["status"] != "matched"
        ):
            report.metrics.task_completion_status = "partial"
        report.stage = "finished"
        artifacts.finish("completed")
        return report
    except (KeyboardInterrupt, asyncio.CancelledError):
        report.termination_reason = "interrupted"
        artifacts.finish("interrupted", "Execution interrupted")
        raise
    except Exception as error:
        status = (
            "evaluation_error"
            if report.stage == "judge"
            else "caller_error"
            if report.stage == "caller"
            else "execution_error"
        )
        if isinstance(error, (TimeoutError, ConversationTimeoutError)):
            status = "evaluation_timeout" if report.stage == "judge" else "timeout"
        if status == "caller_error":
            report.error_code = (
                "caller_validation_exhausted" if isinstance(error, ModelValidationExhausted)
                else "caller_generation_failed"
            )
        if report.termination_reason is None:
            report.termination_reason = "error"
        artifacts.finish(status, str(error) or f"{report.stage} {type(error).__name__}")
        raise RunFailure(report) from error
    finally:
        artifacts.close()
