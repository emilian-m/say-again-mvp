"""Cancellable Ollama requests, durable raw outputs and one bounded schema repair."""

from pathlib import Path
from typing import Callable, TypeVar
import httpx
from pydantic import BaseModel
from sayagain.artifacts import atomic_json, redact_urls
from sayagain.runtime import remaining, seconds

T = TypeVar("T", bound=BaseModel)


class ModelValidationExhausted(ValueError):
    """Both the original model response and its single repair failed validation."""


class StructuredClient:
    def __init__(
        self,
        endpoint: str,
        model: str,
        role: str,
        prompt_version: str,
        artifact_dir: Path | None = None,
    ):
        self.endpoint, self.model, self.role = endpoint, model, role
        self.prompt_version, self.artifact_dir = prompt_version, artifact_dir
        self.calls = 0

    async def generate(
        self,
        system: str,
        messages: list[dict],
        schema: type[T],
        max_tokens: int,
        validate: Callable[[T], T] | None = None,
        schema_override: dict | None = None,
    ) -> T:
        self.calls += 1
        messages = list(messages)
        for attempt in (1, 2):
            payload = {
                "model": self.model,
                "messages": [{"role": "system", "content": system}, *messages],
                "format": schema_override
                if schema_override is not None
                else schema.model_json_schema(),
                "stream": False,
                "options": {"num_predict": max_tokens, "temperature": 0},
            }
            record = {
                "role": self.role,
                "call": self.calls,
                "attempt": attempt,
                "prompt_version": self.prompt_version,
                "request": payload,
                "response": None,
                "finish_reason": None,
                "validation_error": None,
            }
            path = (
                self.artifact_dir / f"{self.role}-{self.calls:03d}-{attempt}.json"
                if self.artifact_dir
                else None
            )

            def save():
                if path:
                    atomic_json(path, record)

            timeout = remaining(seconds("OLLAMA_TIMEOUT_SECONDS", 180))
            record["timeout_seconds"] = timeout
            save()
            try:
                async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                    response = await client.post(
                        f"{self.endpoint.rstrip('/')}/api/chat", json=payload
                    )
                # Preserve the exact response body even if it is not JSON or HTTP failed.
                record["http_status"] = response.status_code
                record["raw_response"] = response.text
                save()
                response.raise_for_status()
                result = response.json()
                record["response"] = result
                record["finish_reason"] = result.get("done_reason")
                save()
            except BaseException as error:
                record["transport_error"] = redact_urls(str(error)) or type(error).__name__
                save()
                if isinstance(error, httpx.TimeoutException):
                    raise TimeoutError(
                        f"Ollama {self.role} {type(error).__name__} "
                        f"(HTTP timeout {timeout:.1f}s)"
                    ) from error
                raise
            content = result.get("message", {}).get("content", "")
            try:
                parsed = schema.model_validate_json(content)
                if validate:
                    parsed = validate(parsed)
            except (ValueError, TypeError) as error:
                record["validation_error"] = str(error)
                save()
                if attempt == 2:
                    raise ModelValidationExhausted(
                        f"{self.role} output invalid after one repair: {error}"
                    ) from error
                repair = f"Your response failed validation: {error}. Return only valid JSON matching the schema and the original facts. Use existing turn IDs. Do not invent or alter facts."
                record["repair_instruction"] = repair
                save()
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": repair},
                ]
                continue
            record["validated"] = True
            save()
            return parsed
        raise AssertionError("unreachable")
