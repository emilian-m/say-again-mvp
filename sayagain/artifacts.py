"""A run exists before its scenario is parsed and survives every handled failure."""

import json
import logging
import platform
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from sayagain.models import EvalReport
from sayagain.prompts import CALLER_PROMPT_VERSION, JUDGE_PROMPT_VERSION


def sanitize_endpoint(endpoint: str) -> str:
    """Keep the service location for diagnostics, never URL credentials."""
    try:
        url = urlsplit(endpoint)
        if url.scheme in {"http", "https", "ws", "wss"} and url.hostname:
            authority = url.netloc.rsplit("@", 1)[-1]
            return url._replace(netloc=authority, query="", fragment="").geturl()
    except ValueError:
        pass
    return "[redacted endpoint]"


def redact_urls(text: str) -> str:
    # Transport exceptions and HTTP request logs can repeat credential-bearing URLs.
    return re.sub(r"(?i)\b(?:https?|wss?)://\S+", "[redacted URL]", text)


class RunLogFormatter(logging.Formatter):
    def format(self, record):
        return redact_urls(super().format(record))


def utc():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, payload):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


class RunArtifacts:
    def __init__(self, root: str | Path, configuration: dict):
        self.started = time.monotonic()
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:10]
        self.directory = Path(root).resolve() / run_id
        self.directory.mkdir(parents=True, exist_ok=False)
        (self.directory / "models").mkdir()
        configuration = configuration.copy()
        for key in ("ollama_endpoint", "sut_endpoint"):
            if key in configuration:
                configuration[key] = sanitize_endpoint(configuration[key])
        self.report = EvalReport(
            run_id=run_id,
            run_directory=str(self.directory),
            started_at=utc(),
            caller_prompt_version=CALLER_PROMPT_VERSION,
            judge_prompt_version=JUDGE_PROMPT_VERSION,
            configuration={
                **configuration,
                "python": platform.python_version(),
                "platform": platform.platform(),
            },
        )
        self.handler = logging.FileHandler(self.directory / "run.log", encoding="utf-8")
        # Transport DEBUG records can include headers, audio and transcript frames.
        self.handler.addFilter(logging.Filter("sayagain"))
        self.handler.setFormatter(RunLogFormatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(self.handler)
        self.checkpoint()
        print(f"Run directory: {self.directory}", flush=True)

    def checkpoint(self):
        self.report.metrics.iteration_count = sum(
            t.speaker == "bot" for t in self.report.transcript.turns
        )
        self.report.metrics.total_duration_ms = (time.monotonic() - self.started) * 1000
        attempts = [json.loads(p.read_text()) for p in (self.directory / "models").glob("*.json")]
        self.report.model_statistics = {
            "requests": len(attempts),
            "first_attempt_failures": sum(
                a.get("attempt") == 1
                and (a.get("validation_error") is not None or a.get("transport_error") is not None)
                for a in attempts
            ),
            "repairs": sum(a.get("attempt") == 2 for a in attempts),
            "unrepaired_requests": sum(
                a.get("attempt") == 2
                and (a.get("validation_error") is not None or a.get("transport_error") is not None)
                for a in attempts
            ),
        }
        atomic_json(self.directory / "evaluation.json", self.report.model_dump(mode="json"))

    def close(self):
        logging.getLogger().removeHandler(self.handler)
        self.handler.close()

    def finish(self, status: str, error: str | None = None):
        self.report.status = status
        self.report.error = redact_urls(error) if error else error
        self.report.ended_at = utc()
        self.checkpoint()
