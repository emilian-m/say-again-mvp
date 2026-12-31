"""Versioned scenario, transcript and execution contracts."""

from datetime import date, time
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

from sayagain.locales import Locale

LanguageProfile = Literal["hochdeutsch", "broken_german", "standard_english", "hesitant_english"]
NoiseProfile = Literal["none", "moderate", "heavy_train"]
TaskCompletionStatus = Literal["completed", "partial", "failed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Persona(StrictModel):
    name: str
    role: str
    style: str


class InputProfile(StrictModel):
    language_profile: LanguageProfile
    noise_profile: NoiseProfile


class CallerBehaviors(StrictModel):
    max_turns: Annotated[int, Field(gt=0)] = 5
    max_failed_corrections: Annotated[int, Field(strict=True, gt=0)] = 3


class Caller(StrictModel):
    persona: Persona
    goal: str
    input_profile: InputProfile
    behaviors: CallerBehaviors = Field(default_factory=CallerBehaviors)


class SUTConnection(StrictModel):
    transport: Literal["websocket"]
    endpoint: str

    @field_validator("endpoint")
    @classmethod
    def endpoint_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("WebSocket endpoint required")
        return value


class Appointment(StrictModel):
    doctor: str
    original_date: date
    original_time: time
    requested_date: date
    requested_time: time

    @field_validator("original_time", "requested_time")
    @classmethod
    def minute_precision(cls, value):
        if value.second or value.microsecond or value.tzinfo:
            raise ValueError("Appointment times must be local and minute-precision")
        return value


class Scenario(StrictModel):
    locale: Locale = "de-DE"  # Legacy scenario files predate locale selection.
    name: str
    description: str = ""
    appointment: Appointment | None = None
    caller: Caller
    sut: SUTConnection

    @model_validator(mode="after")
    def check_language(self):
        english = self.caller.input_profile.language_profile.endswith("_english")
        if english != (self.locale == "en-US"):
            raise ValueError("Caller language profile conflicts with scenario locale")
        return self


class TurnEvent(StrictModel):
    id: str = ""
    speaker: Literal["caller", "bot"]
    text: str
    timestamp_ms: Annotated[float, Field(ge=0)]
    state: Literal["generated", "sent", "received"] = "received"
    audio_file: str | None = None
    tts_input_text: str | None = None
    sut_transcription: str | None = None


class CallTranscript(StrictModel):
    turns: list[TurnEvent] = Field(default_factory=list)

    @model_validator(mode="after")
    def assign_ids(self):
        for i, turn in enumerate(self.turns):
            if not turn.id:
                turn.id = f"t{i + 1:03d}"
        if len({t.id for t in self.turns}) != len(self.turns):
            raise ValueError("Turn IDs must be unique")
        return self

    @property
    def text(self) -> str:
        return "\n".join(f"{t.id} {t.speaker}: {t.text}" for t in self.turns)


class CallResult(StrictModel):
    transcript: CallTranscript
    termination_reason: str = "exchange_limit"
    duration_ms: float = 0


class CallerScript(StrictModel):
    utterances: list[str] = Field(min_length=1)

    @field_validator("utterances")
    @classmethod
    def nonempty(cls, value):
        if any(not t.strip() for t in value):
            raise ValueError("Caller utterances must not be empty")
        return value


class SynthesizedUtterance(StrictModel):
    text: str
    audio: bytes
    media_type: str
    sample_rate_hz: int = Field(gt=0)
    tts_input_text: str | None = None


Slot = Literal["date", "time"]


class CorrectionAttempt(StrictModel):
    caller_turn_id: Annotated[str, Field(pattern=r"^t[0-9]{3,}$")]
    reply_turn_id: Annotated[str, Field(pattern=r"^t[0-9]{3,}$")]
    corrected_slots: list[Slot]
    contradicted_again: list[Slot]


class AppointmentCorrections(StrictModel):
    limit: int = Field(gt=0)
    attempts: list[CorrectionAttempt] = Field(default_factory=list)
    stop_slots: list[Slot] = Field(default_factory=list)
    registry_counts: dict[Literal["EFFORT-005", "EFFORT-006"], Annotated[int, Field(ge=0)]] = (
        Field(default_factory=lambda: {"EFFORT-005": 0, "EFFORT-006": 0})
    )


class EvaluationMetrics(StrictModel):
    appointment_corrections: AppointmentCorrections | None = None
    task_completion_status: TaskCompletionStatus | None = None
    llm_task_completion_status: TaskCompletionStatus | None = None
    task_completion_evidence: list[str] = Field(default_factory=list)
    task_completion_turn_ids: list[str] = Field(default_factory=list)
    slot_check: dict = Field(default_factory=lambda: {"status": "unavailable"})
    iteration_count: Annotated[int, Field(ge=0)] = 0
    duration_ms: Annotated[float, Field(ge=0)] = 0
    judge_duration_ms: float = 0
    total_duration_ms: float = 0
    misunderstood_phrase_count: int | None = None
    misunderstood_responses: list[str] | None = None


class EvalReport(StrictModel):
    schema_version: Literal[2] = 2
    run_id: str
    run_directory: str
    status: str = "running"
    stage: str = "startup"
    termination_reason: str | None = None
    error: str | None = None
    # Exported diagnostics must never carry arbitrary exception text.
    error_code: Literal["caller_validation_exhausted", "caller_generation_failed"] | None = None
    started_at: str
    ended_at: str | None = None
    caller_prompt_version: str
    judge_prompt_version: str
    scenario_name: str | None = None
    configuration: dict = Field(default_factory=dict)
    model_statistics: dict = Field(default_factory=dict)
    metrics: EvaluationMetrics = Field(default_factory=EvaluationMetrics)
    transcript: CallTranscript = Field(default_factory=CallTranscript)
    warnings: list[str] = Field(default_factory=list)
