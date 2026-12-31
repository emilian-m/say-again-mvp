import asyncio
import base64
import json
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from websockets.asyncio.server import serve
from sayagain.artifacts import RunArtifacts
from sayagain.models import SynthesizedUtterance
from sayagain.runner import ConversationTimeoutError, run_call, _parse_websocket_response
from sayagain.scenario import load_scenario

SCENARIO = Path(__file__).parents[1] / "scenarios/de_clear_formal.yaml"
OPUS = b"OggSOpusHeadpayload"


class Caller:
    async def next_utterance(self, *args):
        return "Hello"


class TTS:
    async def synthesize(self, scenario, script):
        return [
            SynthesizedUtterance(
                text=script.utterances[0],
                audio=b"wav",
                media_type="audio/wav",
                sample_rate_hz=16000,
            )
        ]


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("setting", [None, "0", "1"])
def test_audio_exchange_and_transcription(monkeypatch, tmp_path, language, setting, caplog):
    monkeypatch.delenv("SAYAGAIN_LOG_TRANSCRIPTS", raising=False)
    if setting is not None:
        monkeypatch.setenv("SAYAGAIN_LOG_TRANSCRIPTS", setting)
    caplog.set_level("DEBUG")
    monkeypatch.setattr("sayagain.runner.wav_to_opus", AsyncMock(return_value=OPUS))
    monkeypatch.setattr("sayagain.runner.opus_to_wav", AsyncMock(return_value=b"wav"))

    async def run():
        async def handler(ws):
            request = json.loads(await ws.recv())
            assert base64.b64decode(request["audio_bytes"]) == OPUS
            await ws.send(
                json.dumps(
                    {
                        "type": "audio.output",
                        "codec": "opus",
                        "audio_bytes": base64.b64encode(OPUS).decode(),
                        "metadata": {"language": language},
                        "response": "Hello back",
                        "transcription": "What SUT heard",
                    }
                )
            )

        async with serve(handler, "127.0.0.1", 0) as server:
            scenario = load_scenario(SCENARIO.with_name(f"{language}_clear_formal.yaml"))
            scenario.caller.behaviors.max_turns = 1
            scenario.sut.endpoint = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            return await run_call(scenario, Caller(), TTS(), tmp_path)

    artifacts = RunArtifacts(tmp_path, {})
    try:
        result = asyncio.run(run())
    finally:
        artifacts.close()
    log = (artifacts.directory / "run.log").read_text()
    assert ("Client said: 'Hello'" in log) == (setting == "1")
    assert ("SUT said: 'Hello back'" in log) == (setting == "1")
    assert "What SUT heard" not in log
    assert "audio_bytes" not in log
    assert [t.text for t in result.transcript.turns] == ["Hello", "Hello back"]
    assert result.transcript.turns[0].sut_transcription == "What SUT heard"
    assert result.transcript.turns[0].state == "sent"
    assert result.termination_reason == "exchange_limit"
    assert (tmp_path / "turn00_sut.wav").read_bytes() == b"wav"


def test_timeout_before_first_reply_retains_sent_caller(monkeypatch, tmp_path):
    monkeypatch.setenv("CALL_TIMEOUT_SECONDS", "0.1")
    monkeypatch.setattr("sayagain.runner.wav_to_opus", AsyncMock(return_value=OPUS))

    async def run():
        async def handler(ws):
            await ws.recv()
            await ws.wait_closed()

        artifacts = RunArtifacts(tmp_path, {})
        try:
            async with serve(handler, "127.0.0.1", 0) as server:
                scenario = load_scenario(SCENARIO)
                scenario.sut.endpoint = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
                with pytest.raises(ConversationTimeoutError):
                    await run_call(scenario, Caller(), TTS(), artifacts.directory, artifacts)
            assert len(artifacts.report.transcript.turns) == 1
            assert artifacts.report.transcript.turns[0].state == "sent"
            assert artifacts.report.metrics.duration_ms >= 90
            assert artifacts.report.metrics.iteration_count == 0
        finally:
            artifacts.close()

    asyncio.run(run())


@pytest.mark.parametrize(
    "response",
    [
        {"type": "audio.error", "message": "pipeline failed"},
        {"type": "audio.output", "codec": "wav"},
        {"type": "audio.output", "codec": "opus", "response": "Hello", "audio_bytes": "bad"},
    ],
)
def test_invalid_response_rejected(response):
    with pytest.raises(Exception):
        _parse_websocket_response(json.dumps(response))
