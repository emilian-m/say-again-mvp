"""Load versioned system prompts bundled with Say-Again."""

from importlib.resources import files

CALLER_PROMPT_VERSION = "1.0.0"
JUDGE_PROMPT_VERSION = "2.0.0"


def load_prompt(role: str, version: str) -> str:
    """Load and normalize a role-specific semantic-versioned prompt."""
    path = files("sayagain").joinpath("prompts", f"{role}-v{version}.txt")
    return " ".join(path.read_text(encoding="utf-8").split())


CALLER_SYSTEM_PROMPT = load_prompt("caller", CALLER_PROMPT_VERSION)
JUDGE_SYSTEM_PROMPT = load_prompt("judge", JUDGE_PROMPT_VERSION)
