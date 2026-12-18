"""Independent agents used by the evaluator."""

from sayagain.agents.caller_agent import (
    CallerPhraseAgent,
    OllamaCallerAgent,
)
from sayagain.agents.judge_agent import JudgeAgent, OllamaJudgeAgent

__all__ = [
    "CallerPhraseAgent",
    "JudgeAgent",
    "OllamaCallerAgent",
    "OllamaJudgeAgent",
]
