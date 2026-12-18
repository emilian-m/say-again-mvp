import asyncio
import base64
import io
import json
import wave
from pathlib import Path

import pytest
from websockets.asyncio.server import serve

from sayagain.models import SynthesizedUtterance
from sayagain.runner import (
    ConversationTimeoutError,
    _parse_websocket_response,
    run_call,
)
from sayagain.scenario import load_scenario


def wav_bytes() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 800000)
    return output.getvalue()


def test_audio_exchange(monkeypatch, tmp_path):
    audio = wav_bytes()
    opus = b"OggSOpusHeadpayload"
    monkeypatch.setattr("sayagain.runner.wav_to_opus", lambda value: opus)
    monkeypatch.setattr("sayagain.runner.opus_to_wav", lambda value: audio)
    scenario = load_scenario(Path(__file__).parent.parent / "scenarios/de_clear_formal.yaml")
    scenario.caller.behaviors.max_turns = 1

    class Caller:
        async def next_utterance(self, scenario, transcript):
            return "Hello"

    class Synthesizer:
        async def synthesize(self, scenario, script):
            return [SynthesizedUtterance(
                text=script.utterances[0], audio=audio,
                media_type="audio/wav", sample_rate_hz=16000,
            )]

    async def exchange():
        async def handler(websocket):
            request = json.loads(await websocket.recv())
            assert request["type"] == "audio.input"
            assert request["codec"] == "opus"
            assert base64.b64decode(request["audio_bytes"]) == opus
            await websocket.send(json.dumps({
                "type": "audio.output",
                "codec": "opus",
                "audio_bytes": base64.b64encode(opus).decode("ascii"),
                "response": "Hello back",
            }))

        async with serve(handler, "127.0.0.1", 0, max_size=16 * 1024 * 1024) as server:
            port = server.sockets[0].getsockname()[1]
            scenario.sut.endpoint = f"ws://127.0.0.1:{port}"
            return await run_call(scenario, Caller(), Synthesizer(), tmp_path)

    result = asyncio.run(exchange())
    assert [turn.text for turn in result.transcript.turns] == ["Hello", "Hello back"]
    assert (tmp_path / "turn00_caller.wav").read_bytes() == audio
    assert (tmp_path / "turn00_sut.wav").read_bytes() == audio


def test_call_times_out(monkeypatch):
    scenario = load_scenario(Path(__file__).parent.parent / "scenarios/de_clear_formal.yaml")
    scenario.caller.behaviors.max_turns = 1
    monkeypatch.setenv("CALL_TIMEOUT_SECONDS", "0.01")

    class Caller:
        async def next_utterance(self, scenario, transcript):
            await asyncio.sleep(1)
            return "Too late"

    async def exchange():
        async def handler(websocket):
            await websocket.wait_closed()

        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            scenario.sut.endpoint = f"ws://127.0.0.1:{port}"
            return await run_call(scenario, Caller(), object())

    with pytest.raises(ConversationTimeoutError, match="timed out"):
        asyncio.run(exchange())


@pytest.mark.parametrize("response", [
    {"type": "audio.error", "message": "pipeline failed"},
    {"type": "error", "message": "invalid request"},
    {"type": "audio.output", "codec": "wav", "response": "Hello", "audio_bytes": base64.b64encode(b"OggSOpusHead").decode()},
    {"type": "audio.output", "codec": "opus", "response": "Hello", "audio_bytes": "not-base64"},
    {"type": "audio.output", "codec": "opus", "response": "Hello", "audio_bytes": base64.b64encode(b"not opus").decode()},
])
def test_invalid_audio_response_is_rejected(response):
    with pytest.raises(RuntimeError):
        _parse_websocket_response(json.dumps(response))
