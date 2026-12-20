import json
from datetime import time
from pathlib import Path
import pytest
from sayagain.appointments import facts, slot_check, caller_fidelity
from sayagain.agents.caller_agent import CallerTurnResponse
from sayagain.agents.judge_agent import JudgeResult, OllamaJudgeAgent
from sayagain.models import CallTranscript, TurnEvent
from sayagain.scenario import load_scenario

ROOT = Path(__file__).parents[1]


def scenario():
    return load_scenario(ROOT / "scenarios/de_train_broken_german.yaml")


def transcript(text):
    return CallTranscript(turns=[TurnEvent(speaker="bot", text=text, timestamp_ms=1)])


def frozen(name):
    return CallTranscript.model_validate(
        {"turns": json.loads((ROOT / "tests/fixtures" / f"{name}.json").read_text())["turns"]}
    )


def test_real_false_positive_is_blocked():
    t = frozen("wrong-confirmation")
    result = slot_check(scenario(), t, ["t004"])
    assert result["status"] == "contradicted"
    assert result["contradictions"] == ["date", "time"]


def test_real_correction_replaces_early_wrong_year():
    t = frozen("corrected-confirmation")
    assert slot_check(scenario(), t, ["t006"])["status"] == "matched"


@pytest.mark.parametrize(
    "text,status",
    [
        ("Der Termin am 22. Februar 2007 um 13:30 Uhr ist eingetragen.", "contradicted"),
        ("Der Termin am 22. Februar 2027 um 13:00 Uhr ist eingetragen.", "contradicted"),
        ("Der Termin am 22. Februar um 13:30 Uhr ist eingetragen.", "unknown"),
        ("Der Termin am 22. Februar 2027 um halb zwei ist eingetragen.", "unknown"),
        ("Der Termin am 22.02.2027 um 13:30 Uhr ist eingetragen.", "matched"),
        ("Der Termin am 2027-02-22 um 13:30 Uhr ist eingetragen.", "matched"),
        ("Ist der Termin am 22. Februar 2027 um 13:30 Uhr bestätigt?", "unknown"),
        ("Der Termin am 22. Februar 2027 um 13:30 Uhr ist nicht bestätigt.", "unknown"),
        ("Der Termin am 22. Februar 2027 von 10:00 Uhr ist auf 13:30 Uhr verschoben.", "matched"),
    ],
)
def test_conservative_confirmation(text, status):
    t = transcript(text)
    assert slot_check(scenario(), t, ["t001"])["status"] == status


def test_date_dots_are_not_clock_times():
    assert facts("22.02.2027 um 13:30 Uhr").times == [time(13, 30)]


@pytest.mark.parametrize("refs", [[], ["t001"], ["unknown"], ["t002", "t002"]])
def test_bad_judge_references(refs):
    t = CallTranscript(
        turns=[
            TurnEvent(speaker="caller", text="Request", timestamp_ms=0),
            TurnEvent(speaker="bot", text="Reply", timestamp_ms=1),
        ]
    )
    with pytest.raises(ValueError):
        OllamaJudgeAgent._validate_result(
            JudgeResult(
                task_completion_status="completed",
                task_completion_turn_ids=refs,
                misunderstood_turn_ids=[],
            ),
            t,
        )


def test_identical_text_different_turns_count_separately():
    t = CallTranscript(
        turns=[
            TurnEvent(speaker="bot", text="Wie bitte?", timestamp_ms=0),
            TurnEvent(speaker="bot", text="Wie bitte?", timestamp_ms=1),
        ]
    )
    result = JudgeResult(
        task_completion_status="failed",
        task_completion_turn_ids=[],
        misunderstood_turn_ids=["t001", "t002"],
    )
    assert OllamaJudgeAgent._validate_result(result, t).misunderstood_turn_ids == ["t001", "t002"]


def test_effective_report_overrides_false_positive_without_repair(monkeypatch, tmp_path):
    import asyncio
    from unittest.mock import AsyncMock
    from sayagain.runner import run_scenario
    from sayagain.models import CallResult

    t = frozen("wrong-confirmation")

    async def call(scenario, caller, synthesizer, output_dir, artifacts):
        artifacts.report.transcript = t
        artifacts.report.termination_reason = "caller_done"
        return CallResult(transcript=t)

    judge = AsyncMock(
        return_value=JudgeResult(
            task_completion_status="completed",
            task_completion_turn_ids=["t004"],
            misunderstood_turn_ids=[],
        )
    )
    monkeypatch.setattr("sayagain.runner.run_call", call)
    monkeypatch.setattr("sayagain.runner.OllamaJudgeAgent.evaluate", judge)
    report = asyncio.run(
        run_scenario(
            str(ROOT / "scenarios/de_train_broken_german.yaml"),
            "http://unused",
            output_dir=tmp_path,
        )
    )
    assert report.metrics.llm_task_completion_status == "completed"
    assert report.metrics.task_completion_status == "failed"
    assert report.metrics.slot_check["contradictions"] == ["date", "time"]
    assert report.metrics.task_completion_evidence == [t.turns[3].text]
    assert judge.await_count == 1


def test_caller_cannot_round_target_time():
    with pytest.raises(ValueError, match="rounded"):
        caller_fidelity(
            CallerTurnResponse(
                utterance="Ich möchte bei Dr. Wagner am 22. Februar 2027 von 10:00 Uhr auf 13:00 Uhr verschieben.",
                done=False,
            ),
            scenario(),
            CallTranscript(),
        )


def test_original_time_is_allowed_and_target_preserved():
    value = CallerTurnResponse(
        utterance="Bitte den Termin bei Dr. Wagner am 22. Februar 2027 von 10:00 Uhr auf 13:30 Uhr verschieben.",
        done=False,
    )
    assert caller_fidelity(value, scenario(), CallTranscript()) is value


def test_short_correction_is_allowed_but_wrong_year_not_accepted():
    t = transcript("Ihr Termin am 22. Februar 2007 um 13:30 Uhr ist eingetragen.")
    with pytest.raises(ValueError):
        caller_fidelity(CallerTurnResponse(utterance=None, done=True), scenario(), t)
    with pytest.raises(ValueError):
        caller_fidelity(CallerTurnResponse(utterance="Alles korrekt.", done=False), scenario(), t)
    correction = CallerTurnResponse(utterance="Ich meine 22. Februar 2027.", done=False)
    assert caller_fidelity(correction, scenario(), t) is correction


def test_pending_acknowledgment_is_not_completion():
    t = transcript("Alles klar. Ich prüfe die Verfügbarkeit.")
    with pytest.raises(ValueError):
        caller_fidelity(CallerTurnResponse(utterance=None, done=True), scenario(), t)


def test_mixed_clock_formats_preserve_spoken_order():
    assert facts("von 10 Uhr auf 13:30 Uhr").times == [time(10), time(13, 30)]
    assert facts("von 09:30 Uhr auf 15 Uhr").times == [time(9, 30), time(15)]


def test_judge_grammar_allows_only_bot_ids(monkeypatch):
    import asyncio
    from sayagain.agents.judge_agent import OllamaJudgeAgent

    t = frozen("corrected-confirmation")
    agent = OllamaJudgeAgent("http://unused", "model")

    async def generate(*args, **kwargs):
        schema = kwargs["schema_override"]
        for field in ["task_completion_turn_ids", "misunderstood_turn_ids"]:
            assert schema["properties"][field]["items"]["enum"] == ["t002", "t004", "t006"]
        return JudgeResult(
            task_completion_status="completed",
            task_completion_turn_ids=["t006"],
            misunderstood_turn_ids=["t002"],
        )

    monkeypatch.setattr(agent.client, "generate", generate)
    assert asyncio.run(agent.evaluate(scenario(), t)).task_completion_turn_ids == ["t006"]


@pytest.mark.parametrize(
    "text",
    [
        "Der Termin vom 22. Februar 2027 um 10 Uhr wurde erfolgreich um 13:30 Uhr verschoben.",
        "Der Termin vom 22. Februar 2027 um 13:30 Uhr wurde verschieben.",
    ],
)
def test_observed_rescheduling_result_forms(text):
    assert slot_check(scenario(), transcript(text), ["t001"])["status"] == "matched"


def test_unknown_or_pending_rescheduling_is_not_completed():
    assert (
        slot_check(
            scenario(),
            transcript("Der Termin am 22. Februar 2027 um 13:30 Uhr kann verschieben werden."),
            ["t001"],
        )["status"]
        == "unknown"
    )


def test_first_request_preserves_doctor_and_never_renames_it():
    for text in [
        "Am 22. Februar 2027 bitte auf 13:30 Uhr verschieben.",
        "Bei Dr. Müller am 22. Februar 2027 bitte auf 13:30 Uhr verschieben.",
    ]:
        with pytest.raises(ValueError):
            caller_fidelity(
                CallerTurnResponse(utterance=text, done=False), scenario(), CallTranscript()
            )


def test_hypothetical_confirmation_is_unknown():
    t = transcript(
        "Falls der Termin am 22. Februar 2027 um 13:30 Uhr bestätigt ist, melden wir uns."
    )
    assert slot_check(scenario(), t, ["t001"])["status"] == "unknown"


def test_possible_change_is_not_an_affirmative_confirmation():
    t = transcript("Ihr Termin am 22. Februar 2027 um 13:30 Uhr kann verschoben werden.")
    assert slot_check(scenario(), t, ["t001"])["status"] == "unknown"


def test_caller_cannot_claim_verified_clock_or_year_is_wrong():
    t = transcript("Ihr Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr ist bestätigt.")
    with pytest.raises(ValueError, match="Do not invent"):
        caller_fidelity(
            CallerTurnResponse(utterance="Das Datum und die Uhrzeit sind falsch.", done=False),
            scenario(),
            t,
        )


def test_future_rescheduling_promise_is_not_completed_action():
    t = transcript("Ihr Termin am 22. Februar 2027 wird um 13:30 Uhr verschoben.")
    assert slot_check(scenario(), t, ["t001"])["status"] == "unknown"


def test_pending_done_repair_requests_confirmation_not_invented_correction():
    with pytest.raises(ValueError, match="affirmative full appointment confirmation"):
        caller_fidelity(
            CallerTurnResponse(utterance=None, done=True),
            scenario(),
            transcript("Alles klar. Ich prüfe die Verfügbarkeit."),
        )


@pytest.mark.parametrize(
    "text",
    [
        "Der Termin bei DR Wagner vom 22. Februar 2027 um 13:30 Uhr wurde erfolgreich von 10:00 Uhr versetzt.",
        "Ja, der Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr ist korrekt.",
        "Der Termin am 22. Februar 2027 wurde um 13:30 Uhr von 10:00 Uhr versetzt.",
    ],
)
def test_observed_destination_before_original_and_explicit_correctness(text):
    assert slot_check(scenario(), transcript(text), ["t001"])["status"] == "matched"


def test_caller_asserting_correctness_is_not_bot_evidence():
    t = CallTranscript(
        turns=[
            TurnEvent(
                speaker="caller",
                text="Der Termin am 22. Februar 2027 um 13:30 Uhr ist korrekt.",
                timestamp_ms=0,
            ),
            TurnEvent(speaker="bot", text="Ja.", timestamp_ms=1),
        ]
    )
    assert slot_check(scenario(), t, ["t002"])["status"] == "unknown"
