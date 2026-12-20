"""Caller utterances have explicit, validated continuing/finished states."""

import json
from pathlib import Path
from typing import Protocol
from pydantic import BaseModel, ConfigDict, model_validator
from sayagain.models import CallTranscript, Scenario
from sayagain.appointments import caller_fidelity, slot_check
from sayagain.ollama_client import StructuredClient
from sayagain.prompts import CALLER_PROMPT_VERSION, CALLER_SYSTEM_PROMPT


class CallerPhraseAgent(Protocol):
    async def next_utterance(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> str | None: ...


class CallerTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    utterance: str | None
    done: bool

    @model_validator(mode="after")
    def validate_turn(self):
        if self.done and self.utterance is not None:
            raise ValueError("A finished turn requires utterance=null")
        if not self.done and (not self.utterance or not self.utterance.strip()):
            raise ValueError("A continuing caller turn must include an utterance")
        return self


class OllamaCallerAgent:
    prompt_version = CALLER_PROMPT_VERSION

    def __init__(self, endpoint: str, model: str, artifact_dir: Path | None = None):
        self.client = StructuredClient(endpoint, model, "caller", self.prompt_version, artifact_dir)

    def validate(self, value: CallerTurnResponse, scenario: Scenario, transcript: CallTranscript):
        if value.done and not transcript.turns:
            raise ValueError("Caller cannot finish before the first turn")
        return caller_fidelity(value, scenario, transcript)

    async def next_utterance(self, scenario: Scenario, transcript: CallTranscript) -> str | None:
        data = {
            "caller": scenario.caller.model_dump(mode="json"),
            "confirmation_check": slot_check(
                scenario, transcript, [t.id for t in transcript.turns if t.speaker == "bot"]
            ),
            "appointment": scenario.appointment.model_dump(mode="json")
            if scenario.appointment
            else None,
        }
        messages = [
            {
                "role": "user",
                "content": "<scenario_data>"
                + json.dumps(data, ensure_ascii=False)
                + "</scenario_data>",
            }
        ]
        for turn in transcript.turns:
            if turn.speaker == "caller":
                messages.append(
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {"done": False, "utterance": turn.text}, ensure_ascii=False
                        ),
                    }
                )
            else:
                messages.append(
                    {
                        "role": "user",
                        "content": json.dumps(
                            {"bot_turn_id": turn.id, "bot_response": turn.text}, ensure_ascii=False
                        ),
                    }
                )
        output_schema = {
            "anyOf": [
                {
                    "type": "object",
                    "properties": {"done": {"const": True}, "utterance": {"type": "null"}},
                    "required": ["done", "utterance"],
                    "additionalProperties": False,
                },
                {
                    "type": "object",
                    "properties": {
                        "done": {"const": False},
                        "utterance": {"type": "string", "minLength": 1},
                    },
                    "required": ["done", "utterance"],
                    "additionalProperties": False,
                },
            ]
        }
        parsed = await self.client.generate(
            CALLER_SYSTEM_PROMPT,
            messages,
            CallerTurnResponse,
            100,
            lambda x: self.validate(x, scenario, transcript),
            schema_override=output_schema,
        )
        return parsed.utterance
