"""Judge agent: evaluate task completion and misunderstood SUT responses."""

import asyncio
import html
import json
import logging
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from sayagain.models import CallTranscript, Scenario
from sayagain.ollama_client import chat
from sayagain.prompts import JUDGE_PROMPT_VERSION, JUDGE_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class JudgeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_completion_status: Literal["completed", "partial", "failed"]
    task_completion_evidence: list[str]
    misunderstood_responses: list[str]


class JudgeAgent(Protocol):
    """Assess task completion and failed understanding."""

    async def evaluate(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> JudgeResult:
        """Return the judge assessment with exact transcript evidence."""


class OllamaJudgeAgent:
    """Evaluate calls with a versioned MVP judge prompt."""

    prompt_version = JUDGE_PROMPT_VERSION

    def __init__(self, endpoint: str, model: str) -> None:
        self._endpoint = endpoint
        self._model = model

    async def evaluate(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> JudgeResult:
        logger.info("Judge agent: evaluating transcript (prompt v%s).", self.prompt_version)
        return await asyncio.to_thread(self._evaluate_sync, scenario, transcript)

    def _evaluate_sync(
        self, scenario: Scenario, transcript: CallTranscript
    ) -> JudgeResult:
        evaluation_data = json.dumps(
            {
                "scenario_name": scenario.name,
                "description": scenario.description,
                "caller_goal": scenario.caller.goal,
                "transcript": transcript.text,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        response = chat(
            self._endpoint,
            self._model,
            JUDGE_SYSTEM_PROMPT,
            [{
                "role": "user",
                "content": (
                    "<evaluation_data>"
                    f"{html.escape(evaluation_data, quote=False)}"
                    "</evaluation_data>"
                ),
            }],
            JudgeResult,
            max_tokens=400,
        )
        parsed = JudgeResult.model_validate_json(response)
        return self._validate_result(parsed, transcript)

    @staticmethod
    def _validate_result(
        result: JudgeResult, transcript: CallTranscript
    ) -> JudgeResult:
        transcript_text = transcript.text
        if any(
            not quote.strip() or quote not in transcript_text
            for quote in result.task_completion_evidence
        ):
            raise ValueError("Task-completion evidence must quote the transcript.")

        bot_responses = [
            turn.text for turn in transcript.turns if turn.speaker == "bot"
        ]
        if any(
            not quote.strip() or quote not in bot_responses
            for quote in result.misunderstood_responses
        ):
            raise ValueError(
                "Misunderstood responses must exactly match SUT transcript turns."
            )
        return result
