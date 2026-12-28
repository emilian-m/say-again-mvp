import asyncio
import json
from pathlib import Path
import pytest
from sayagain.agents.caller_agent import CallerTurnResponse
from sayagain.ollama_client import StructuredClient
from sayagain.runner import RunFailure, run_scenario
from sayagain.models import TurnEvent


@pytest.mark.parametrize(
    "content",
    [
        {},
        {"utterance": None, "done": False},
        {"utterance": " ", "done": False},
        {"utterance": "Danke", "done": True},
        {"utterance": None, "done": "true"},
    ],
)
def test_invalid_caller_states_are_not_done(content):
    with pytest.raises(ValueError):
        CallerTurnResponse.model_validate(content)


def test_explicit_caller_states():
    assert CallerTurnResponse(utterance=None, done=True).done
    assert CallerTurnResponse(utterance="Hallo", done=False).utterance == "Hallo"


class FakeHTTP:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, url, json):
        self.requests.append(json)
        content = next(self.replies)
        import httpx

        return httpx.Response(
            200,
            json={"message": {"content": content}, "done_reason": "stop"},
            request=httpx.Request("POST", url),
        )


def test_raw_output_saved_before_validation_and_one_repair(monkeypatch, tmp_path):
    fake = FakeHTTP(['{"utterance":null,"done":false}', '{"utterance":"Hallo","done":false}'])
    monkeypatch.setattr("sayagain.ollama_client.httpx.AsyncClient", lambda **kw: fake)
    client = StructuredClient("http://local", "model", "caller", "2.0.0", tmp_path)
    result = asyncio.run(client.generate("prompt", [], CallerTurnResponse, 100))
    assert result.utterance == "Hallo"
    records = [json.loads(p.read_text()) for p in sorted(tmp_path.glob("*.json"))]
    assert len(records) == 2
    assert records[0]["validation_error"] and records[0]["raw_response"]
    assert records[0]["repair_instruction"]
    assert records[1]["validated"]
    assert records[0]["request"]["options"]["num_predict"] == 100


def test_second_invalid_response_is_final(monkeypatch, tmp_path):
    fake = FakeHTTP(["{}", "{}"])
    monkeypatch.setattr("sayagain.ollama_client.httpx.AsyncClient", lambda **kw: fake)
    with pytest.raises(ValueError, match="after one repair"):
        asyncio.run(
            StructuredClient("http://local", "model", "caller", "2", tmp_path).generate(
                "prompt", [], CallerTurnResponse, 100
            )
        )
    assert len(fake.requests) == 2


@pytest.mark.parametrize("language, reply, clarification", [
    ("en", "Confirmed with Dr. Weber on January 15, 2027 at 3 PM.",
     "Please also confirm the doctor is Dr. Schneider."),
    ("de", "Termin bei Dr. Weber am 15. Januar 2027 um 15 Uhr bestätigt.",
     "Bitte bestätigen Sie auch den Arztnamen: Dr. Schneider."),
])
def test_repeated_wrong_doctor_allows_clarification_without_repair(
    monkeypatch, language, reply, clarification
):
    from sayagain.agents.caller_agent import OllamaCallerAgent
    from sayagain.models import CallTranscript
    from sayagain.scenario import load_scenario

    scenario = load_scenario(f"scenarios/{language}_clear_formal.yaml")
    agent = OllamaCallerAgent("http://unused", "model")
    fake = FakeHTTP([json.dumps({"utterance": clarification, "done": False})] * 2
                    + [json.dumps({"utterance": None, "done": True})])
    monkeypatch.setattr("sayagain.ollama_client.httpx.AsyncClient", lambda **kw: fake)
    turns = [TurnEvent(speaker="caller", text=scenario.caller.goal, timestamp_ms=0)]
    for i in range(2):
        turns.append(TurnEvent(speaker="bot", text=reply, timestamp_ms=2*i+1))
        history = CallTranscript(turns=turns)
        assert asyncio.run(agent.next_utterance(scenario, history)) == clarification
        turns.append(TurnEvent(speaker="caller", text=clarification, timestamp_ms=2*i+2))
    turns.append(TurnEvent(speaker="bot", text=reply.replace("Weber", "Schneider"), timestamp_ms=5))
    assert asyncio.run(agent.next_utterance(scenario, CallTranscript(turns=turns))) is None
    assert len(fake.requests) == 3


def test_caller_validation_exhaustion_records_safe_code(monkeypatch, tmp_path):
    fake = FakeHTTP(["{}", "{}"])
    monkeypatch.setattr("sayagain.ollama_client.httpx.AsyncClient", lambda **kw: fake)

    async def invalid_call(scenario, caller, synthesizer, output_dir, artifacts):
        artifacts.report.stage = "caller"
        await caller.next_utterance(scenario, artifacts.report.transcript)

    monkeypatch.setattr("sayagain.runner.run_call", invalid_call)
    with pytest.raises(RunFailure) as failure:
        asyncio.run(run_scenario("scenarios/en_clear_formal.yaml", "http://unused", output_dir=tmp_path))
    report = failure.value.report
    assert report.status == "caller_error"
    assert report.error_code == "caller_validation_exhausted"
    assert report.model_statistics["unrepaired_requests"] == 1
    assert len(fake.requests) == 2


def test_invalid_scenario_still_has_report(tmp_path):
    invalid = tmp_path / "bad.yaml"
    invalid.write_text("- not a mapping")
    with pytest.raises(RunFailure) as error:
        asyncio.run(run_scenario(str(invalid), "http://unused", output_dir=tmp_path / "runs"))
    report = error.value.report
    assert report.status == "execution_error" and report.stage == "startup"
    assert report.metrics.task_completion_status is None
    assert (Path(report.run_directory) / "evaluation.json").is_file()


def test_caller_failure_retains_completed_turns_and_audio(monkeypatch, tmp_path):
    async def failed_call(scenario, caller, synthesizer, output_dir, artifacts):
        for n in range(2):
            for speaker in ("caller", "bot"):
                filename = f"turn{n:02d}_{'sut' if speaker == 'bot' else speaker}.wav"
                (output_dir / filename).write_bytes(b"existing audio")
                artifacts.report.transcript.turns.append(
                    TurnEvent(
                        id=f"t{len(artifacts.report.transcript.turns) + 1:03d}",
                        speaker=speaker,
                        text="Already exchanged",
                        timestamp_ms=n,
                        audio_file=filename,
                    )
                )
        artifacts.report.stage = "caller"
        raise RuntimeError("caller service unavailable")

    monkeypatch.setattr("sayagain.runner.run_call", failed_call)
    for _ in range(2):
        with pytest.raises(RunFailure) as error:
            asyncio.run(
                run_scenario(
                    str(Path(__file__).parents[1] / "scenarios/de_clear_formal.yaml"),
                    "http://unused",
                    output_dir=tmp_path,
                )
            )
        report = error.value.report
        assert report.error_code == "caller_generation_failed"
        assert report.metrics.iteration_count == 2
        assert len(report.transcript.turns) == 4
        assert report.metrics.task_completion_status is None
        assert len(list(Path(report.run_directory).glob("*.wav"))) == 4
    assert len(list(tmp_path.glob("*/evaluation.json"))) == 2


def test_caller_generation_schema_excludes_null_continuation(monkeypatch):
    from sayagain.agents.caller_agent import OllamaCallerAgent
    from sayagain.models import CallTranscript
    from sayagain.scenario import load_scenario

    caller = OllamaCallerAgent("http://unused", "model")

    async def generate(*args, **kwargs):
        variants = kwargs["schema_override"]["anyOf"]
        assert variants[1]["properties"]["done"] == {"const": False}
        assert variants[1]["properties"]["utterance"]["type"] == "string"
        assert variants[0]["properties"]["done"] == {"const": True}
        assert variants[0]["properties"]["utterance"]["type"] == "null"
        return CallerTurnResponse(utterance="Hello", done=False)

    monkeypatch.setattr(caller.client, "generate", generate)
    scenario = load_scenario(Path(__file__).parents[1] / "scenarios/de_clear_formal.yaml")
    scenario.appointment = None
    assert asyncio.run(caller.next_utterance(scenario, CallTranscript())) == "Hello"


def test_caller_continues_actual_roles_without_protocol_metadata(monkeypatch):
    from sayagain.agents.caller_agent import OllamaCallerAgent
    from sayagain.models import CallTranscript, TurnEvent
    from sayagain.scenario import load_scenario

    agent = OllamaCallerAgent("http://unused", "model")

    async def generate(system, messages, *args, **kwargs):
        assert [m["role"] for m in messages] == ["user", "assistant", "user"]
        assert json.loads(messages[1]["content"])["utterance"] == "Request"
        assert json.loads(messages[2]["content"]) == {
            "bot_turn_id": "t002",
            "bot_response": "Confirmed",
        }
        assert "sut_transcription" not in str(messages)
        return CallerTurnResponse(utterance=None, done=True)

    monkeypatch.setattr(agent.client, "generate", generate)
    t = CallTranscript(
        turns=[
            TurnEvent(speaker="caller", text="Request", timestamp_ms=0),
            TurnEvent(speaker="bot", text="Confirmed", timestamp_ms=1),
        ]
    )
    assert (
        asyncio.run(
            agent.next_utterance(
                load_scenario(Path(__file__).parents[1] / "scenarios/de_clear_formal.yaml"), t
            )
        )
        is None
    )


def test_endpoint_credentials_stay_out_of_run_files(monkeypatch, tmp_path):
    import logging

    ollama = "https://alice:privatepass@[::1]:11434/base?key=privatekey#privatefrag"
    sut = "wss://bob:otherpass@example.invalid/ws?token=privatetoken#otherfrag"
    seen = []

    async def failed_call(scenario, caller, *args):
        seen.append((caller.client.endpoint, scenario.sut.endpoint))
        logging.warning("Connection to %s failed", ollama)
        raise RuntimeError(f"Failed connecting to {sut}")

    monkeypatch.setattr("sayagain.runner.run_call", failed_call)
    with pytest.raises(RunFailure) as failure:
        asyncio.run(run_scenario("scenarios/de_clear_formal.yaml", ollama, sut, output_dir=tmp_path))
    assert seen == [(ollama, sut)]
    root = Path(failure.value.report.run_directory)
    config = json.loads((root / "evaluation.json").read_text())["configuration"]
    assert config["ollama_endpoint"] == "https://[::1]:11434/base"
    assert config["sut_endpoint"] == "wss://example.invalid/ws"
    snapshot = json.loads((root / "scenario.json").read_text())
    assert snapshot["sut"]["endpoint"] == config["sut_endpoint"]
    secrets = (
        "alice", "privatepass", "privatekey", "privatefrag",
        "bob", "otherpass", "privatetoken", "otherfrag",
    )
    for path in root.rglob("*"):
        if path.is_file():
            content = path.read_text()
            for value in secrets:
                assert value not in content


def test_malformed_endpoint_is_redacted_before_scenario_load(tmp_path):
    with pytest.raises(RunFailure) as failure:
        asyncio.run(
            run_scenario("missing.yaml", "https://user:secret@[invalid", output_dir=tmp_path)
        )
    report = Path(failure.value.report.run_directory) / "evaluation.json"
    assert "secret" not in report.read_text()


def test_caller_read_timeout_is_reported(monkeypatch, tmp_path):
    import httpx
    from unittest.mock import AsyncMock, MagicMock

    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "150")
    monkeypatch.setenv("CALL_TIMEOUT_SECONDS", "300")
    monkeypatch.setattr("sayagain.runner.connect", MagicMock())
    client = FakeHTTP([])
    client.post = AsyncMock(side_effect=httpx.ReadTimeout(""))
    factory = MagicMock(return_value=client)
    monkeypatch.setattr("sayagain.ollama_client.httpx.AsyncClient", factory)
    with pytest.raises(RunFailure) as failure:
        asyncio.run(run_scenario("scenarios/de_clear_formal.yaml", "http://local", output_dir=tmp_path))
    report = failure.value.report
    assert report.status == report.termination_reason == "timeout"
    assert report.stage == "caller"
    assert "Ollama caller ReadTimeout" in report.error
    assert "150.0s" in report.error
    factory.assert_called_once_with(timeout=150, trust_env=False)
    trace = Path(report.run_directory) / "models/caller-001-1.json"
    assert json.loads(trace.read_text())["transport_error"] == "ReadTimeout"
