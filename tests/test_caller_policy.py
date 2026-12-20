from pathlib import Path
from sayagain.caller_policy import followup_policy
from sayagain.models import CallTranscript, TurnEvent
from sayagain.scenario import load_scenario


def scenario():
    return load_scenario(Path(__file__).parents[1] / "scenarios/de_train_broken_german.yaml")


def transcript(text):
    return CallTranscript(turns=[TurnEvent(speaker="bot", text=text, timestamp_ms=1)])


def test_first_request_is_free_speech_but_never_done_or_null():
    schema, policy = followup_policy(scenario(), CallTranscript())
    assert schema["properties"]["done"] == {"const": False}
    assert schema["properties"]["utterance"]["type"] == "string"
    assert "enum" not in schema["properties"]["utterance"]


def test_pending_matching_facts_cannot_generate_false_clock_corrections():
    schema, policy = followup_policy(
        scenario(),
        transcript("Der Termin bei Dr. Wagner am 22. Februar 2027 wird um 13:30 Uhr verschoben."),
    )
    assert policy["action"] == "request_affirmative_confirmation"
    assert schema["properties"]["done"] == {"const": False}
    assert schema["properties"]["utterance"]["enum"] == [
        "Bitte bestätigen Sie den Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr verbindlich."
    ]


def test_correct_final_confirmation_allows_only_done():
    schema, policy = followup_policy(
        scenario(),
        transcript("Der Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr ist bestätigt."),
    )
    assert policy["action"] == "confirmed_goal"
    assert schema["properties"]["done"] == {"const": True}
    assert schema["properties"]["utterance"] == {"type": "null"}


def test_explicit_mismatch_requires_canonical_correction_not_success():
    schema, policy = followup_policy(
        scenario(),
        transcript("Der Termin bei Dr. Wagner am 22. Februar 2007 um 13:00 Uhr ist bestätigt."),
    )
    assert policy["action"] == "correct_explicit_mismatch"
    text = schema["properties"]["utterance"]["enum"][0]
    assert "2027" in text and "13:30" in text and "2007" not in text
    assert schema["properties"]["done"] == {"const": False}


def test_real_question_keeps_free_continuing_speech():
    schema, policy = followup_policy(scenario(), transcript("Wie heißen Sie?"))
    assert policy["action"] == "answer_or_clarify"
    assert schema["properties"]["done"] == {"const": False}
    assert "enum" not in schema["properties"]["utterance"]


def test_unstructured_goals_keep_model_completion_choice():
    s = scenario()
    s.appointment = None
    schema, policy = followup_policy(s, transcript("Alles erledigt."))
    assert len(schema["anyOf"]) == 2


def test_backend_ignoring_the_followup_enum_is_rejected_locally():
    import pytest
    from sayagain.agents.caller_agent import CallerTurnResponse
    from sayagain.caller_policy import validate_policy

    schema, _ = followup_policy(
        scenario(),
        transcript("Der Termin bei Dr. Wagner am 22. Februar 2027 wird um 13:30 Uhr verschoben."),
    )
    with pytest.raises(ValueError, match="permitted follow-up"):
        validate_policy(
            CallerTurnResponse(done=False, utterance="Die Uhrzeit wurde falsch angegeben."), schema
        )
    expected = schema["properties"]["utterance"]["enum"][0]
    assert (
        validate_policy(CallerTurnResponse(done=False, utterance=expected), schema).utterance
        == expected
    )
