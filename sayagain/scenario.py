"""Load, validate, and guard scenario YAML files."""

from pathlib import Path
from typing import Any

import yaml

from sayagain.guardrails import ScenarioInputGuardrail
from sayagain.models import Scenario


def load_scenario(path: str | Path) -> Scenario:
    """Load a scenario, validate its schema, then enforce input guardrails."""
    with Path(path).open(encoding="utf-8") as file:
        data: Any = yaml.safe_load(file)
    if not isinstance(data, dict):
        raise ValueError("Scenario YAML must contain a mapping at its root.")
    scenario = Scenario.model_validate(data)
    ScenarioInputGuardrail.validate(scenario)
    return scenario


def screen_scenario(scenario: Scenario) -> list[str]:
    """Inspect scenario input and return guardrail findings as text."""
    return [
        f"{ScenarioInputGuardrail.name}: {finding}"
        for finding in ScenarioInputGuardrail.inspect(scenario)
    ]
