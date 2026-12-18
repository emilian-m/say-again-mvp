"""Consolidated Pydantic models for scenarios, calls, and evaluation reports."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

# Scenario definitions
LanguageProfile = Literal["hochdeutsch", "broken_german"]
NoiseProfile = Literal["none", "moderate", "heavy_train"]
SUTTransport = Literal["websocket"]
SpeakerRole = Literal["caller", "bot"]
TaskCompletionStatus = Literal["completed", "partial", "failed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Scenario models
class Persona(StrictModel):
    name: str
    role: str
    style: str


class InputProfile(StrictModel):
    language_profile: LanguageProfile
    noise_profile: NoiseProfile


class CallerBehaviors(StrictModel):
    max_turns: Annotated[int, Field(gt=0)] = 12


class Caller(StrictModel):
    persona: Persona
    goal: str
    input_profile: InputProfile
    behaviors: CallerBehaviors = Field(default_factory=CallerBehaviors)


class SUTConnection(StrictModel):
    transport: SUTTransport
    endpoint: str | None = None

    @model_validator(mode="after")
    def validate_endpoint(self) -> "SUTConnection":
        if not self.endpoint:
            raise ValueError(f"{self.transport} SUT transport requires an endpoint")
        return self


class Scenario(StrictModel):
    name: str
    description: str = ""
    caller: Caller
    sut: SUTConnection


# Call result and transcript models
class TurnEvent(StrictModel):
    speaker: SpeakerRole
    text: str
    timestamp_ms: Annotated[float, Field(ge=0)]


class CallTranscript(StrictModel):
    turns: list[TurnEvent] = Field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(f"{turn.speaker}: {turn.text}" for turn in self.turns)


class CallResult(StrictModel):
    transcript: CallTranscript


# Caller phrase and speech synthesis models
class CallerScript(StrictModel):
    utterances: list[str] = Field(min_length=1)

    @field_validator("utterances")
    @classmethod
    def validate_utterances(cls, utterances: list[str]) -> list[str]:
        if any(not utterance.strip() for utterance in utterances):
            raise ValueError("Caller utterances must not be empty.")
        return utterances


class SynthesizedUtterance(StrictModel):
    text: str
    audio: bytes
    media_type: str
    sample_rate_hz: int = Field(gt=0)


class EvaluationMetrics(StrictModel):
    task_completion_status: TaskCompletionStatus
    task_completion_evidence: list[str] = Field(default_factory=list)
    iteration_count: Annotated[int, Field(ge=0)]
    duration_ms: Annotated[float, Field(ge=0)]
    misunderstood_phrase_count: Annotated[int, Field(ge=0)] | None = None
    misunderstood_responses: list[str] | None = None


class EvalReport(StrictModel):
    caller_prompt_version: str
    judge_prompt_version: str
    scenario_name: str
    metrics: EvaluationMetrics
    transcript: CallTranscript
    warnings: list[str] = Field(default_factory=list)
