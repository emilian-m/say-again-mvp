"""Load versioned system prompts bundled with Say-Again."""

from importlib.resources import files

CALLER_PROMPT_VERSION = "3.0.0"
JUDGE_PROMPT_VERSION = "3.1.0"


def load_prompt(role: str, version: str) -> str:
    """Load and normalize a role-specific semantic-versioned prompt."""
    path = files("sayagain").joinpath("prompts", f"{role}-v{version}.txt")
    return " ".join(path.read_text(encoding="utf-8").split())


CALLER_SYSTEM_PROMPT = load_prompt("caller", CALLER_PROMPT_VERSION)
JUDGE_SYSTEM_PROMPT = load_prompt("judge", JUDGE_PROMPT_VERSION)


def caller_prompt(locale):
    if locale == "en-US":
        return load_prompt("caller-en-US", CALLER_PROMPT_VERSION)
    return CALLER_SYSTEM_PROMPT


def judge_prompt(locale):
    if locale == "en-US":
        return JUDGE_SYSTEM_PROMPT + (
            " Evaluate US English. Interpret month/day/year dates and AM/PM times. "
            "3 PM equals 15:00. Do not infer missing years or ambiguous meridiems."
        )
    return JUDGE_SYSTEM_PROMPT
