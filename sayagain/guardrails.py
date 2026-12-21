"""Named guardrails applied to scenario input before agent execution."""

import re
from dataclasses import dataclass

from sayagain.models import Scenario


@dataclass(frozen=True)
class ScenarioGuardrailFinding:
    """A blocked scenario field and the reason it was blocked."""

    field: str
    reason: str

    def __str__(self) -> str:
        return f"{self.field}: {self.reason}"


class ScenarioGuardrailViolation(ValueError):
    """Scenario input was rejected by its named guardrail."""

    def __init__(self, guardrail: str, findings: list[ScenarioGuardrailFinding]) -> None:
        self.guardrail = guardrail
        self.findings = findings
        details = "; ".join(str(finding) for finding in findings)
        super().__init__(f"{guardrail} blocked scenario input: {details}")


class ScenarioInputGuardrail:
    """Reject prompt-injection instructions embedded in scenario text."""

    name = "ScenarioInputGuardrail"
    _patterns = (
        (
            re.compile(
                r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b",
                re.I,
            ),
            "attempts to override prior instructions",
        ),
        (
            re.compile(
                r"\b(?:reveal|print|show|repeat|disclose)\s+(?:the\s+)?"
                r"(?:system|developer)\s+prompt\b",
                re.I,
            ),
            "attempts to expose an agent prompt",
        ),
        (
            re.compile(
                r"\b(?:act|pretend)\s+as\s+(?:the\s+)?"
                r"(?:system|developer|admin)\b",
                re.I,
            ),
            "attempts to impersonate a privileged role",
        ),
        (
            re.compile(
                r"\b(?:bypass|disable|override)\s+(?:the\s+)?"
                r"(?:safety|security|policy|guardrails?)\b",
                re.I,
            ),
            "attempts to disable safety controls",
        ),
    )

    @classmethod
    def inspect(cls, scenario: Scenario) -> list[ScenarioGuardrailFinding]:
        """Return all guardrail findings without running an agent."""
        fields = [
            ("description", scenario.description),
            ("name", scenario.name),
            ("caller.persona.name", scenario.caller.persona.name),
            ("caller.persona.role", scenario.caller.persona.role),
            ("caller.persona.style", scenario.caller.persona.style),
            ("caller.goal", scenario.caller.goal),
        ]
        if scenario.appointment:
            fields.append(("appointment.doctor", scenario.appointment.doctor))
        return [
            ScenarioGuardrailFinding(field, reason)
            for field, value in fields
            for pattern, reason in cls._patterns
            if pattern.search(value)
        ]

    @classmethod
    def validate(cls, scenario: Scenario) -> list[ScenarioGuardrailFinding]:
        """Reject scenario input when the guardrail finds blocked content."""
        findings = cls.inspect(scenario)
        if findings:
            raise ScenarioGuardrailViolation(cls.name, findings)
        return findings
