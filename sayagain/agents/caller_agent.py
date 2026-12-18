"""Caller agent: generate only the evaluator's next caller utterance."""

import asyncio
import html
import json
import logging
from typing import Protocol

from pydantic import BaseModel, ConfigDict, model_validator

from sayagain.models import CallTranscript, Scenario
from sayagain.ollama_client import chat
from sayagain.prompts import CALLER_PROMPT_VERSION, CALLER_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class CallerPhraseAgent(Protocol):
    """Generate the caller's next phrase or end the conversation."""

    async def next_utterance(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> str | None:
        """Return the next utterance or None to end the call."""


class CallerTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance: str | None = None
    done: bool = False

    @model_validator(mode="after")
    def validate_turn(self) -> "CallerTurnResponse":
        if self.done:
            self.utterance = None
        if not self.done and (self.utterance is None or not self.utterance.strip()):
            raise ValueError("A continuing caller turn must include an utterance.")
        return self


class OllamaCallerAgent:
    """Generate caller turns with a versioned caller prompt."""

    prompt_version = CALLER_PROMPT_VERSION

    def __init__(self, endpoint: str, model: str) -> None:
        self._endpoint = endpoint
        self._model = model

    async def next_utterance(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> str | None:
        if self._conversation_is_complete(transcript):
            return None
        logger.info(
            "Caller agent: generating utterance (prompt v%s).",
            self.prompt_version,
        )
        return await asyncio.to_thread(self._generate_sync, scenario, transcript)

    @staticmethod
    def _conversation_is_complete(transcript: CallTranscript) -> bool:
        if len(transcript.turns) < 2 or transcript.turns[-1].speaker != "bot":
            return False
        text = transcript.turns[-1].text.casefold().strip()
        if "?" in text:
            return False
        closing_phrases = (
            "gerne geschehen",
            "gern geschehen",
            "termin ist festgelegt",
            "termin ist vereinbart",
            "termin wurde vereinbart",
            "termin wurde festgelegt",
            "termin ist bestätigt",
            "alles klar",
            "schönen tag",
        )
        return any(phrase in text for phrase in closing_phrases)

    def _generate_sync(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> str | None:
        scenario_data = json.dumps(
            {
                "caller": scenario.caller.model_dump(mode="json"),
                "conversation": [
                    {"speaker": turn.speaker, "text": turn.text}
                    for turn in transcript.turns
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        response = chat(
            self._endpoint,
            self._model,
            CALLER_SYSTEM_PROMPT,
            [{
                "role": "user",
                "content": (
                    "<scenario_data>"
                    f"{html.escape(scenario_data, quote=False)}"
                    "</scenario_data>"
                ),
            }],
            CallerTurnResponse,
            max_tokens=100,
        )
        return CallerTurnResponse.model_validate_json(response).utterance
