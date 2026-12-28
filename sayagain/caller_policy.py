"""Constrain appointment follow-up actions using verified facts, not model arithmetic."""

import re
from sayagain import english
from sayagain.appointments import MONTHS, slot_check


def turn_schema(done, utterances=None):
    speech = {"type": "null"} if done else {"type": "string", "minLength": 1}
    if utterances is not None:
        speech = {"type": "string", "enum": utterances}
    return {
        "type": "object",
        "properties": {"done": {"const": done}, "utterance": speech},
        "required": ["done", "utterance"],
        "additionalProperties": False,
    }


def followup_policy(scenario, transcript):
    if scenario.appointment is None:
        return {"anyOf": [turn_schema(True), turn_schema(False)]}, {"action": "free_conversation"}
    en = scenario.locale == "en-US"
    a = scenario.appointment
    bots = [t for t in transcript.turns if t.speaker == "bot"]
    check = slot_check(scenario, transcript, [t.id for t in bots])
    if not bots:
        return turn_schema(False), {"action": "initial_request", "confirmation_check": check}
    if check["status"] == "matched":
        # Preserve the option to clarify a genuinely different/omitted doctor's name.
        turn = next(t for t in bots if t.id == check["turn_id"])
        surname = a.doctor.split()[-1]
        if re.search(r"\b" + re.escape(surname) + r"\b", turn.text, re.I):
            return turn_schema(True), {"action": "confirmed_goal", "confirmation_check": check}
        clarification = (
            f"Please also confirm the doctor is {a.doctor}."
            if en
            else f"Bitte bestätigen Sie auch den Arztnamen: {a.doctor}."
        )
        return {"anyOf": [turn_schema(True), turn_schema(False, [clarification])]}, {
            "action": "confirmed_time_or_clarify_doctor",
            "confirmation_check": check,
        }
    date = f"{a.requested_date.day}. {MONTHS[a.requested_date.month - 1].capitalize()} {a.requested_date.year}"
    target = (
        english.describe(a)
        if en
        else f"den Termin bei {a.doctor} am {date} um {a.requested_time:%H:%M} Uhr"
    )
    if check["status"] == "contradicted":
        correction = (
            f"I meant {target}. Please confirm the corrected details."
            if en
            else f"Ich meine {target}. Bitte bestätigen Sie die korrigierten Angaben."
        )
        return turn_schema(False, [correction]), {
            "action": "correct_explicit_mismatch",
            "confirmation_check": check,
        }
    actual = check.get("actual", {})
    if (
        actual
        and all(
            actual.get(k) is not None and actual[k] == v
            for k, v in check.get("expected", {}).items()
        )
        and "?" not in bots[-1].text
    ):
        clarification = (
            f"Please confirm {target}."
            if en
            else f"Bitte bestätigen Sie {target} verbindlich."
        )
        return turn_schema(False, [clarification]), {
            "action": "request_affirmative_confirmation",
            "confirmation_check": check,
        }
    # Genuine questions/missing facts retain free speech, but cannot end the call.
    return turn_schema(False), {"action": "answer_or_clarify", "confirmation_check": check}


def validate_policy(value, schema):
    """Check the dynamic constraints locally even if a backend ignores its format."""
    for variant in schema.get("anyOf", [schema]):
        properties = variant["properties"]
        if value.done != properties["done"]["const"]:
            continue
        speech = properties["utterance"]
        if speech.get("type") == "null" and value.utterance is None:
            return value
        if isinstance(value.utterance, str) and value.utterance.strip():
            if "enum" not in speech or value.utterance in speech["enum"]:
                return value
    raise ValueError("Response must use exactly one of the permitted follow-up actions")
