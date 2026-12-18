"""Shared Ollama chat transport for independent evaluator agents."""

import json
from urllib.request import Request, urlopen

from pydantic import BaseModel


def chat(
    endpoint: str,
    model: str,
    system: str,
    messages: list[dict[str, str]],
    schema: type[BaseModel],
    max_tokens: int,
) -> str:
    """Send one structured Ollama chat request."""
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system}, *messages],
        "format": schema.model_json_schema(),
        "stream": False,
        "options": {"num_predict": max_tokens},
    }).encode("utf-8")
    request = Request(
        f"{endpoint.rstrip('/')}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=300) as response:
        result = json.load(response)
    content = result["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Ollama returned an empty response.")
    return content
