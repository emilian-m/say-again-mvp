import asyncio
import json
from typer.testing import CliRunner
from sayagain.artifacts import RunArtifacts
from sayagain.cli import app
from sayagain.runner import RunFailure
from sayagain.tooling import batch


def test_serial_batch_preserves_failures_and_original_order(monkeypatch, tmp_path):
    seen = []

    async def fake(scenario, endpoint, sut, model, voice, root):
        seen.append(scenario)
        artifact = RunArtifacts(root, {})
        report = artifact.report
        report.scenario_name = scenario
        if len(seen) == 2:
            report.stage = "caller"
            artifact.finish("execution_error", "invalid caller")
            artifact.close()
            raise RunFailure(report)
        report.metrics.task_completion_status = "failed"
        artifact.finish("completed")
        artifact.close()
        return report

    monkeypatch.setattr("sayagain.tooling.run_scenario", fake)
    root, summary = asyncio.run(batch(["A", "B"], 3, "endpoint", "model", "voice", "sut", tmp_path))
    assert seen == ["A", "B"] * 3
    assert len(list(root.glob("*/evaluation.json"))) == 6
    assert summary["valid_judgments"] == 5 and summary["execution_failures"] == 1
    assert summary["effective_completed"] == 0
    assert json.loads((root / "batch.json").read_text())["status"] == "completed"


def test_cli_invalid_scenario_exits_nonzero_with_report(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("[]")
    result = CliRunner().invoke(app, ["run", str(path), "--output-dir", str(tmp_path / "runs")])
    assert result.exit_code == 1
    assert len(list((tmp_path / "runs").glob("*/evaluation.json"))) == 1


def test_optional_audio_command_is_discoverable():
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "audio-check" in result.output and "batch" in result.output


def test_interrupted_batch_counts_its_checkpointed_active_run(monkeypatch, tmp_path):
    import pytest

    async def cancel(scenario, endpoint, sut, model, voice, root):
        a = RunArtifacts(root, {})
        a.report.termination_reason = "interrupted"
        a.finish("interrupted", "Cancelled")
        a.close()
        raise asyncio.CancelledError()

    monkeypatch.setattr("sayagain.tooling.run_scenario", cancel)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(batch(["A"], 1, "endpoint", "model", "voice", "sut", tmp_path))
    saved = json.loads(next(tmp_path.glob("*/batch.json")).read_text())
    assert saved["status"] == "interrupted"
    assert len(saved["runs"]) == 1
    assert saved["runs"][0]["status"] == "interrupted"


def test_cli_keeps_private_errors_and_batch_details_out_of_console(monkeypatch):
    async def fail(*args):
        raise RuntimeError("private reply")

    async def batch_result(*args):
        return "results", {"execution_failures": 1, "runs": [{"error": "private reply"}]}

    monkeypatch.setattr("sayagain.cli.prepare_stack", fail)
    monkeypatch.setattr("sayagain.cli.batch_runs", batch_result)
    for args in (["prepare"], ["batch", "scenario.yaml"]):
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 1
        assert "private reply" not in result.output
        assert "RuntimeError" in result.output or "execution_failures" in result.output
