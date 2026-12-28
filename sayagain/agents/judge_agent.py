"""Judge evidence refers to immutable turn IDs; display quotes resolve locally."""

import json
from pathlib import Path
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field
from sayagain.models import CallTranscript, Scenario
from sayagain.ollama_client import StructuredClient
from sayagain.prompts import JUDGE_PROMPT_VERSION, judge_prompt


class JudgeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task_completion_status: Literal["completed", "partial", "failed"]
    task_completion_turn_ids: list[str] = Field(max_length=1)
    misunderstood_turn_ids: list[str]


class JudgeAgent(Protocol):
    async def evaluate(self, scenario: Scenario, transcript: CallTranscript) -> JudgeResult: ...


class OllamaJudgeAgent:
    prompt_version = JUDGE_PROMPT_VERSION

    def __init__(self, endpoint: str, model: str, artifact_dir: Path | None = None):
        self.client = StructuredClient(endpoint, model, "judge", self.prompt_version, artifact_dir)

    @staticmethod
    def _validate_result(result: JudgeResult, transcript: CallTranscript):
        bots = {t.id for t in transcript.turns if t.speaker == "bot"}
        for references in (result.task_completion_turn_ids, result.misunderstood_turn_ids):
            if len(references) != len(set(references)):
                raise ValueError("Evidence IDs must be unique within each list")
            if any(ref not in bots for ref in references):
                raise ValueError("Evidence must reference existing bot turn IDs only")
        if result.task_completion_status == "completed" and not result.task_completion_turn_ids:
            raise ValueError("Completed requires at least one bot confirmation turn ID")
        return result

    async def evaluate(self, scenario: Scenario, transcript: CallTranscript) -> JudgeResult:
        bot_ids = [t.id for t in transcript.turns if t.speaker == "bot"]
        output_schema = JudgeResult.model_json_schema()
        for field in ("task_completion_turn_ids", "misunderstood_turn_ids"):
            output_schema["properties"][field]["items"] = {"type": "string", "enum": bot_ids}
        data = {
            "locale": scenario.locale,
            "allowed_bot_turn_ids": bot_ids,
            "caller_goal": scenario.caller.goal,
            "appointment": scenario.appointment.model_dump(mode="json")
            if scenario.appointment
            else None,
            "transcript": [
                {"id": t.id, "speaker": t.speaker, "text": t.text} for t in transcript.turns
            ],
        }
        return await self.client.generate(
            judge_prompt(scenario.locale),
            [
                {
                    "role": "user",
                    "content": "<evaluation_data>"
                    + json.dumps(data, ensure_ascii=False)
                    + "</evaluation_data>",
                }
            ],
            JudgeResult,
            400,
            lambda x: self._validate_result(x, transcript),
            schema_override=output_schema,
        )
