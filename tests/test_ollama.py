import asyncio
import json
import wave
import io
from pathlib import Path

import pytest

from sayagain.agents import OllamaCallerAgent, OllamaJudgeAgent
from sayagain.models import CallResult, CallTranscript, CallerScript, TurnEvent
from sayagain.speech import PiperSpeechSynthesizer
from sayagain.runner import ConversationTimeoutError, run_scenario
from sayagain.scenario import load_scenario


SCENARIO = Path(__file__).parent.parent / "scenarios/de_clear_formal.yaml"
PROMPTS = Path(__file__).parent.parent / "sayagain/prompts"


def test_ollama_caller_sends_structured_request(monkeypatch):
    requests = []

    def chat(endpoint, model, system, messages, schema, max_tokens):
        requests.append((endpoint, model, system, messages, schema, max_tokens))
        return '{"utterance":"Guten Tag","done":false}'

    monkeypatch.setattr("sayagain.agents.caller_agent.chat", chat)
    caller = OllamaCallerAgent("http://localhost:11434/", "test-model")
    phrase = asyncio.run(caller.next_utterance(load_scenario(SCENARIO), CallTranscript()))
    endpoint, model, system, messages, schema, max_tokens = requests[0]
    assert endpoint == "http://localhost:11434/"
    assert model == "test-model"
    assert max_tokens == 100
    assert "utterance" in schema.model_json_schema()["properties"]
    assert system == (
        " ".join(
            PROMPTS.joinpath("caller-v1.0.0.txt")
            .read_text(encoding="utf-8")
            .split()
        )
    )
    assert "<scenario_data>" in messages[0]["content"]
    assert "do not add thank-you messages" in system
    assert phrase == "Guten Tag"


def test_ollama_caller_ignores_utterance_when_done(monkeypatch):
    def chat(*args, **kwargs):
        return '{"utterance":"Vielen Dank","done":true}'

    monkeypatch.setattr("sayagain.agents.caller_agent.chat", chat)
    caller = OllamaCallerAgent("http://localhost:11434/", "test-model")
    phrase = asyncio.run(caller.next_utterance(load_scenario(SCENARIO), CallTranscript()))
    assert phrase is None


def test_piper_returns_wav(monkeypatch):
    class Voice:
        def synthesize_wav(self, text, wav):
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(22050)
            wav.writeframes(b"\x00\x00")

    monkeypatch.setattr("sayagain.speech.PiperVoice.load", lambda path: Voice())
    synthesizer = PiperSpeechSynthesizer("voice.onnx")
    result = asyncio.run(synthesizer.synthesize(
        load_scenario(SCENARIO), CallerScript(utterances=["Hallo"])
    ))
    with wave.open(io.BytesIO(result[0].audio), "rb") as wav:
        assert wav.getnframes() == 1
        assert wav.getframerate() == result[0].sample_rate_hz == 22050
    assert result[0].text == "Hallo"
    assert result[0].media_type == "audio/wav"


def test_scenario_returns_mvp_report(monkeypatch, tmp_path):
    transcript = CallTranscript(turns=[
        TurnEvent(speaker="caller", text="Hallo", timestamp_ms=0),
        TurnEvent(speaker="bot", text="Guten Tag", timestamp_ms=1),
    ])
    def chat(endpoint, model, system, messages, schema, max_tokens):
        assert endpoint == "http://ollama:11434"
        assert model == "test-model"
        assert "<evaluation_data>" in messages[0]["content"]
        assert max_tokens == 400
        return json.dumps({
            "task_completion_status": "completed",
            "task_completion_evidence": ["caller: Hallo"],
            "misunderstood_responses": ["Guten Tag"],
        })

    async def call(scenario, caller, synthesizer, output_dir):
        assert isinstance(caller, OllamaCallerAgent)
        assert isinstance(synthesizer, PiperSpeechSynthesizer)
        assert scenario.sut.endpoint == "ws://sut:8765"
        assert output_dir == tmp_path
        return CallResult(transcript=transcript)

    monkeypatch.setattr("sayagain.agents.judge_agent.chat", chat)
    monkeypatch.setattr("sayagain.runner.run_call", call)
    report = asyncio.run(run_scenario(
        str(SCENARIO),
        "http://ollama:11434",
        "ws://sut:8765",
        "test-model",
        "voice.onnx",
        tmp_path,
    ))
    assert report.metrics.task_completion_status == "completed"
    assert report.metrics.iteration_count == 1
    assert report.metrics.duration_ms == 1
    assert report.metrics.misunderstood_phrase_count == 1
    assert report.transcript == transcript
    output = json.loads((tmp_path / "evaluation.json").read_text())
    assert output["schema_version"] == 1
    assert output["status"] == "completed"
    assert output["caller_prompt_version"] == "1.0.0"
    assert output["judge_prompt_version"] == "2.0.0"
    assert output["metrics"]["task_completion_status"] == "completed"
    assert output["metrics"]["iteration_count"] == 1
    assert output["transcript"]["turns"][0]["text"] == "Hallo"


def test_scenario_writes_partial_report_on_timeout(monkeypatch, tmp_path):
    transcript = CallTranscript(
        turns=[
            TurnEvent(speaker="caller", text="Hallo", timestamp_ms=0),
            TurnEvent(speaker="bot", text="Wie bitte?", timestamp_ms=5000),
        ]
    )

    async def call(*args):
        raise ConversationTimeoutError(300, transcript)

    monkeypatch.setattr("sayagain.runner.run_call", call)

    with pytest.raises(ConversationTimeoutError, match="300.0"):
        asyncio.run(
            run_scenario(
                str(SCENARIO),
                "http://ollama:11434",
                "ws://sut:8765",
                "test-model",
                "voice.onnx",
                tmp_path,
            )
        )

    output = json.loads((tmp_path / "evaluation.json").read_text())
    assert output["schema_version"] == 1
    assert output["status"] == "timeout"
    assert output["caller_prompt_version"] == "1.0.0"
    assert output["judge_prompt_version"] == "2.0.0"
    assert output["metrics"]["task_completion_status"] == "partial"
    assert output["metrics"]["iteration_count"] == 1
    assert output["metrics"]["duration_ms"] == 5000
    assert output["metrics"]["misunderstood_phrase_count"] is None
    assert output["transcript"]["turns"][0]["text"] == "Hallo"
    assert "300.0 seconds" in output["error"]


def test_scenario_writes_partial_report_on_judge_error(monkeypatch, tmp_path):
    transcript = CallTranscript(
        turns=[TurnEvent(speaker="caller", text="Hallo", timestamp_ms=0)]
    )

    async def call(*args):
        return CallResult(transcript=transcript)

    class Judge:
        async def evaluate(self, scenario, transcript):
            raise ValueError("invalid JSON")

    monkeypatch.setattr("sayagain.runner.run_call", call)
    monkeypatch.setattr("sayagain.runner.OllamaJudgeAgent", lambda *args: Judge())

    with pytest.raises(ValueError, match="invalid JSON"):
        asyncio.run(
            run_scenario(
                str(SCENARIO),
                "http://ollama:11434",
                "ws://sut:8765",
                "test-model",
                "voice.onnx",
                tmp_path,
            )
        )

    output = json.loads((tmp_path / "evaluation.json").read_text())
    assert output["status"] == "evaluation_error"
    assert output["caller_prompt_version"] == "1.0.0"
    assert output["judge_prompt_version"] == "2.0.0"
    assert output["transcript"]["turns"][0]["text"] == "Hallo"
    assert "invalid JSON" in output["error"]


def test_judge_rejects_invented_evidence(monkeypatch):
    transcript = CallTranscript(turns=[TurnEvent(speaker="bot", text="Hallo", timestamp_ms=0)])

    def chat(endpoint, model, system, messages, schema, max_tokens):
        assert system == " ".join(
            PROMPTS.joinpath("judge-v2.0.0.txt")
            .read_text(encoding="utf-8")
            .split()
        )
        return json.dumps({
            "task_completion_status": "completed",
            "task_completion_evidence": ["not in transcript"],
            "misunderstood_responses": [],
        })

    monkeypatch.setattr("sayagain.agents.judge_agent.chat", chat)
    with pytest.raises(ValueError, match="must quote the transcript"):
        asyncio.run(OllamaJudgeAgent("http://localhost", "test").evaluate(
            load_scenario(SCENARIO), transcript
        ))


def test_judge_rejects_non_sut_misunderstanding(monkeypatch):
    transcript = CallTranscript(
        turns=[TurnEvent(speaker="bot", text="Bitte bestätigen Sie.", timestamp_ms=0)]
    )

    monkeypatch.setattr("sayagain.agents.judge_agent.chat", lambda *args, **kwargs: json.dumps({
        "task_completion_status": "partial",
        "task_completion_evidence": ["bot: Bitte bestätigen Sie."],
        "misunderstood_responses": ["invented"],
    }))

    with pytest.raises(ValueError, match="exactly match SUT transcript turns"):
        asyncio.run(
            OllamaJudgeAgent("http://localhost", "test").evaluate(
                load_scenario(SCENARIO), transcript
            )
        )
