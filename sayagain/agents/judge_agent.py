"""Final judge with durable structured output validation."""
import json
from pathlib import Path
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict
from sayagain.models import CallTranscript, Scenario
from sayagain.ollama_client import StructuredClient
from sayagain.prompts import JUDGE_PROMPT_VERSION, JUDGE_SYSTEM_PROMPT

class JudgeResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    task_completion_status: Literal['completed', 'partial', 'failed']
    task_completion_evidence: list[str]
    misunderstood_responses: list[str]

class JudgeAgent(Protocol):
    async def evaluate(self, scenario: Scenario, transcript: CallTranscript) -> JudgeResult: ...

class OllamaJudgeAgent:
    prompt_version = JUDGE_PROMPT_VERSION
    def __init__(self, endpoint: str, model: str, artifact_dir: Path | None = None):
        self.client = StructuredClient(endpoint, model, 'judge', self.prompt_version, artifact_dir)
    @staticmethod
    def _validate_result(result: JudgeResult, transcript: CallTranscript):
        if result.task_completion_status == 'completed' and not result.task_completion_evidence:
            raise ValueError('Completed requires evidence')
        if any(not q or q not in transcript.text for q in result.task_completion_evidence):
            raise ValueError('Task-completion evidence must quote the transcript')
        if any(q not in [t.text for t in transcript.turns if t.speaker == 'bot'] for q in result.misunderstood_responses):
            raise ValueError('Misunderstood responses must exactly match SUT transcript turns')
        return result
    async def evaluate(self, scenario: Scenario, transcript: CallTranscript) -> JudgeResult:
        data = {'caller_goal': scenario.caller.goal, 'transcript': transcript.text}
        return await self.client.generate(JUDGE_SYSTEM_PROMPT,
            [{'role': 'user', 'content': '<evaluation_data>' + json.dumps(data, ensure_ascii=False) + '</evaluation_data>'}],
            JudgeResult, 400, lambda x: self._validate_result(x, transcript))
