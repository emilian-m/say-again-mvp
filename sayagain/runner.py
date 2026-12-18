"""Orchestrate scenario evaluation: load, run call, evaluate, report."""

import asyncio
import base64
import binascii
import json
import logging
import os
import time
from pathlib import Path
from collections.abc import Mapping

from websockets.asyncio.client import connect

from sayagain.audio_codec import opus_to_wav, wav_to_opus
from sayagain.agents import CallerPhraseAgent, OllamaCallerAgent, OllamaJudgeAgent
from sayagain.speech import PiperSpeechSynthesizer, SpeechSynthesizer
from sayagain.models import (
    CallResult,
    CallTranscript,
    CallerScript,
    EvalReport,
    Scenario,
    TurnEvent,
)
from sayagain.prompts import CALLER_PROMPT_VERSION, JUDGE_PROMPT_VERSION
from sayagain.scenario import load_scenario, screen_scenario

logger = logging.getLogger(__name__)


class ConversationTimeoutError(RuntimeError):
    """A call deadline expired with a recoverable transcript."""

    def __init__(self, seconds: float, transcript: CallTranscript) -> None:
        super().__init__(f"Conversation timed out after {seconds:.1f} seconds.")
        self.transcript = transcript


class ConversationCapture:
    """Record alternating caller/bot turns."""

    def __init__(self) -> None:
        self.transcript = CallTranscript()

    def record_exchange(
        self,
        caller_text: str,
        bot_text: str,
        caller_timestamp_ms: float,
        bot_timestamp_ms: float,
    ) -> None:
        self.transcript.turns.extend(
            [
                TurnEvent(
                    speaker="caller",
                    text=caller_text,
                    timestamp_ms=caller_timestamp_ms,
                ),
                TurnEvent(
                    speaker="bot",
                    text=bot_text,
                    timestamp_ms=bot_timestamp_ms,
                ),
            ]
        )

    @property
    def result(self) -> CallResult:
        return CallResult(transcript=self.transcript)


async def run_call(
    scenario: Scenario,
    caller: CallerPhraseAgent,
    synthesizer: SpeechSynthesizer,
    output_dir: str | Path | None = None,
) -> CallResult:
    """Execute the voice call against WebSocket SUT."""
    timeout_seconds = _call_timeout_seconds()
    capture = ConversationCapture()
    try:
        async with asyncio.timeout(timeout_seconds):
            return await _run_call(
                scenario, caller, synthesizer, output_dir, capture
            )
    except TimeoutError as error:
        logger.warning("Conversation timed out after %.1f seconds.", timeout_seconds)
        raise ConversationTimeoutError(
            timeout_seconds, capture.transcript
        ) from error


async def _run_call(
    scenario: Scenario,
    caller: CallerPhraseAgent,
    synthesizer: SpeechSynthesizer,
    output_dir: str | Path | None,
    capture: ConversationCapture,
) -> CallResult:
    """Execute the voice call without the outer deadline."""
    if scenario.sut.transport != "websocket" or not scenario.sut.endpoint:
        raise ValueError("WebSocket SUT endpoint required.")

    started_at = time.perf_counter()
    async with connect(
        scenario.sut.endpoint, max_size=16 * 1024 * 1024, ping_interval=None
    ) as websocket:
        for turn_num in range(scenario.caller.behaviors.max_turns):
            # Get caller's next utterance
            phrase = await caller.next_utterance(scenario, capture.transcript)
            if phrase is None:
                if turn_num == 0:
                    raise ValueError("Caller ended before first turn.")
                break

            # Synthesize speech
            script = CallerScript(utterances=[phrase])
            synth_utterances = await synthesizer.synthesize(scenario, script)
            if len(synth_utterances) != 1:
                raise ValueError("TTS must return one utterance per phrase.")
            utterance = synth_utterances[0]
            if utterance.text != phrase:
                raise ValueError("TTS text must match input.")
            if utterance.media_type != "audio/wav" or not utterance.audio:
                raise ValueError("TTS must return non-empty WAV audio.")

            logger.info("Client said: %s", phrase)
            _dump_audio(turn_num, "caller", utterance.audio, output_dir)
            transport_audio = wav_to_opus(utterance.audio)

            # Send to WebSocket SUT
            turn_started_at = time.perf_counter()
            await websocket.send(
                json.dumps(
                    {
                        "type": "audio.input",
                        "codec": "opus",
                        "audio_bytes": base64.b64encode(transport_audio).decode("ascii"),
                    }
                )
            )

            # Receive response
            raw_response = await websocket.recv()
            response = _parse_websocket_response(raw_response)
            _dump_audio(
                turn_num,
                "sut",
                opus_to_wav(base64.b64decode(json.loads(raw_response)["audio_bytes"])),
                output_dir,
            )
            logger.info("SUT said: %s", response)
            response_at = time.perf_counter()

            capture.record_exchange(
                caller_text=phrase,
                bot_text=response,
                caller_timestamp_ms=(turn_started_at - started_at) * 1000,
                bot_timestamp_ms=(response_at - started_at) * 1000,
            )

    return capture.result


def _call_timeout_seconds() -> float:
    raw_value = os.environ.get("CALL_TIMEOUT_SECONDS", "300")
    try:
        timeout_seconds = float(raw_value)
    except ValueError as error:
        raise ValueError("CALL_TIMEOUT_SECONDS must be a number.") from error
    if timeout_seconds <= 0:
        raise ValueError("CALL_TIMEOUT_SECONDS must be greater than zero.")
    return timeout_seconds


def _judge_timeout_seconds() -> float:
    raw_value = os.environ.get("JUDGE_TIMEOUT_SECONDS", "120")
    try:
        timeout_seconds = float(raw_value)
    except ValueError as error:
        raise ValueError("JUDGE_TIMEOUT_SECONDS must be a number.") from error
    if timeout_seconds <= 0:
        raise ValueError("JUDGE_TIMEOUT_SECONDS must be greater than zero.")
    return timeout_seconds


def _dump_audio(
    turn: int,
    speaker: str,
    audio: bytes,
    output_dir: str | Path | None = None,
) -> None:
    """Save turn audio to the configured output directory."""
    if output_dir:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        (Path(output_dir) / f"turn{turn:02d}_{speaker}.wav").write_bytes(audio)


def _parse_websocket_response(raw_response: str | bytes) -> str:
    """Parse WebSocket SUT response."""
    try:
        response = json.loads(raw_response)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RuntimeError("WebSocket SUT returned invalid JSON.") from error

    if not isinstance(response, Mapping):
        raise RuntimeError("WebSocket SUT response must be a JSON object.")
    if response.get("type") in ("audio.error", "error"):
        raise RuntimeError(str(response.get("message", "WebSocket SUT error.")))
    if response.get("type") != "audio.output":
        raise RuntimeError("WebSocket SUT returned unexpected message type.")
    if response.get("codec") != "opus":
        raise RuntimeError("WebSocket SUT must return Opus audio.")
    response_text = response.get("response")
    if not isinstance(response_text, str) or not response_text.strip():
        raise RuntimeError("WebSocket SUT response must include non-empty text.")
    audio = response.get("audio_bytes")
    if not isinstance(audio, str) or not audio:
        raise RuntimeError("WebSocket SUT response must include WAV audio.")
    try:
        decoded = base64.b64decode(audio, validate=True)
        if not decoded.startswith(b"OggS") or b"OpusHead" not in decoded[:256]:
            raise ValueError("invalid Ogg Opus")
    except (binascii.Error, ValueError) as error:
        raise RuntimeError("WebSocket SUT returned invalid Opus audio.") from error
    return response_text


async def run_scenario(
    scenario_path: str,
    ollama_endpoint: str,
    sut_endpoint: str | None = None,
    model: str = "qwen2.5:7b",
    piper_voice: str = "voices/de_DE-thorsten-medium.onnx",
    output_dir: str | Path = "results",
) -> EvalReport:
    """Load, screen, run, and evaluate a scenario."""
    # Load and screen
    scenario = load_scenario(scenario_path)
    if sut_endpoint is not None:
        scenario.sut.endpoint = sut_endpoint
    warnings = screen_scenario(scenario)

    caller = OllamaCallerAgent(ollama_endpoint, model)
    synthesizer = PiperSpeechSynthesizer(piper_voice)
    judge = OllamaJudgeAgent(ollama_endpoint, model)

    # Run call
    try:
        call_result = await run_call(scenario, caller, synthesizer, output_dir)
    except ConversationTimeoutError as error:
        _write_partial_evaluation(
            scenario,
            error.transcript,
            warnings,
            str(error),
            Path(output_dir),
        )
        raise

    # Evaluate
    judge_timeout_seconds = _judge_timeout_seconds()
    logger.info("Conversation complete; evaluating transcript (limit %.1fs).", judge_timeout_seconds)
    try:
        async with asyncio.timeout(judge_timeout_seconds):
            judge_result = await judge.evaluate(scenario, call_result.transcript)
    except TimeoutError as error:
        message = f"Evaluation timed out after {judge_timeout_seconds:.1f} seconds."
        logger.warning(message)
        _write_partial_evaluation(
            scenario,
            call_result.transcript,
            warnings,
            message,
            Path(output_dir),
            status="evaluation_timeout",
        )
        raise RuntimeError(message) from error
    except Exception as error:
        message = f"Evaluation failed: {error}"
        logger.exception(message)
        _write_partial_evaluation(
            scenario,
            call_result.transcript,
            warnings,
            message,
            Path(output_dir),
            status="evaluation_error",
        )
        raise

    report = EvalReport(
        caller_prompt_version=caller.prompt_version,
        judge_prompt_version=judge.prompt_version,
        scenario_name=scenario.name,
        metrics={
            "task_completion_status": judge_result.task_completion_status,
            "task_completion_evidence": judge_result.task_completion_evidence,
            "iteration_count": _iteration_count(call_result.transcript),
            "duration_ms": _duration_ms(call_result.transcript),
            "misunderstood_phrase_count": len(judge_result.misunderstood_responses),
            "misunderstood_responses": judge_result.misunderstood_responses,
        },
        transcript=call_result.transcript,
        warnings=warnings,
    )
    _write_evaluation(report, Path(output_dir))
    return report


def _write_evaluation(report: EvalReport, output_dir: Path) -> Path:
    """Write the versioned evaluation report and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "evaluation.json"
    temporary_path = output_dir / "evaluation.json.tmp"
    payload = {
        "schema_version": 1,
        "status": "completed",
        **report.model_dump(mode="json"),
    }
    temporary_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(output_path)
    logger.info("Evaluation report written to %s", output_path)
    return output_path


def _write_partial_evaluation(
    scenario: Scenario,
    transcript: CallTranscript,
    warnings: list[str],
    error: str,
    output_dir: Path,
    status: str = "timeout",
) -> Path:
    """Persist the completed part of a call when the deadline expires."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "evaluation.json"
    temporary_path = output_dir / "evaluation.json.tmp"
    payload = {
        "schema_version": 1,
        "status": status,
        "caller_prompt_version": CALLER_PROMPT_VERSION,
        "judge_prompt_version": JUDGE_PROMPT_VERSION,
        "scenario_name": scenario.name,
        "metrics": {
            "task_completion_status": "partial",
            "task_completion_evidence": [],
            "iteration_count": _iteration_count(transcript),
            "duration_ms": _duration_ms(transcript),
            "misunderstood_phrase_count": None,
            "misunderstood_responses": None,
        },
        "transcript": transcript.model_dump(mode="json"),
        "warnings": warnings,
        "error": error,
    }
    temporary_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(output_path)
    logger.warning("Partial evaluation written to %s", output_path)
    return output_path


def _iteration_count(transcript: CallTranscript) -> int:
    """Count completed caller-to-SUT exchanges."""
    return sum(turn.speaker == "bot" for turn in transcript.turns)


def _duration_ms(transcript: CallTranscript) -> float:
    """Return elapsed call time captured by turn timestamps."""
    return max((turn.timestamp_ms for turn in transcript.turns), default=0.0)
