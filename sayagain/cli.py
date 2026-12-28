"""Local evaluation, preparation, serial batches and cached offline audio checks."""

import asyncio
import json
import logging
from pathlib import Path
import typer
from sayagain.artifacts import RunLogFormatter
from sayagain.locales import demo_scenario
from sayagain.runner import RunFailure, run_scenario
from sayagain.tooling import prepare as prepare_stack, batch as batch_runs, audio_check

console_handler = logging.StreamHandler()
console_handler.addFilter(logging.Filter("sayagain"))
console_handler.setFormatter(RunLogFormatter("%(asctime)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[console_handler])
app = typer.Typer(help=__doc__)


def execute(coroutine):
    try:
        return asyncio.run(coroutine)
    except RunFailure as error:
        report = error.report
        typer.echo(f"Error during {report.stage}. Report: {report.run_directory}/evaluation.json", err=True)
        raise typer.Exit(1)
    except Exception as error:
        typer.echo(f"Error: {type(error).__name__}", err=True)
        raise typer.Exit(1)


@app.command()
def run(
    scenario_path: str = typer.Argument(None),
    endpoint: str = typer.Option("http://127.0.0.1:11434", envvar="OLLAMA_HOST"),
    sut_endpoint: str = typer.Option("ws://127.0.0.1:8765"),
    model: str = typer.Option("qwen2.5:7b", envvar="OLLAMA_MODEL"),
    piper_voice: str = typer.Option(None, envvar="PIPER_VOICE"),
    output_dir: Path = typer.Option(Path("results"), envvar="OUTPUT_DIR"),
):
    """Run one scenario; --output-dir is a root containing isolated run directories."""
    report = execute(
        run_scenario(
            scenario_path or demo_scenario(), endpoint, sut_endpoint, model, piper_voice, output_dir
        )
    )
    typer.echo(
        f"Execution: {report.status}; task: {report.metrics.task_completion_status}; end: {report.termination_reason}"
    )
    typer.echo(f"Report: {report.run_directory}/evaluation.json")


@app.command()
def prepare(
    scenario_path: str = typer.Option(None),
    endpoint: str = typer.Option("http://127.0.0.1:11434", envvar="OLLAMA_HOST"),
    sut_endpoint: str = typer.Option("ws://127.0.0.1:8765"),
    model: str = typer.Option("qwen2.5:7b", envvar="OLLAMA_MODEL"),
    piper_voice: str = typer.Option(None, envvar="PIPER_VOICE"),
    output_dir: Path = typer.Option(Path("results"), envvar="OUTPUT_DIR"),
):
    """Explicitly warm/check real models and codecs; readiness polling never does inference."""
    execute(
        prepare_stack(
            scenario_path or demo_scenario(), endpoint, model, piper_voice, sut_endpoint, output_dir
        )
    )
    typer.echo("Prepared: caller speech, Opus codec, Ollama and SUT speech/model paths")


@app.command()
def batch(
    scenarios: list[str] = typer.Argument(...),
    repeats: int = typer.Option(3, min=1),
    endpoint: str = typer.Option("http://127.0.0.1:11434", envvar="OLLAMA_HOST"),
    sut_endpoint: str = typer.Option("ws://127.0.0.1:8765"),
    model: str = typer.Option("qwen2.5:7b", envvar="OLLAMA_MODEL"),
    piper_voice: str = typer.Option(None, envvar="PIPER_VOICE"),
    output_dir: Path = typer.Option(Path("results"), envvar="OUTPUT_DIR"),
):
    """Alternate supplied scenarios serially; never retry a whole failed call."""
    root, summary = execute(
        batch_runs(scenarios, repeats, endpoint, model, piper_voice, sut_endpoint, output_dir)
    )
    # Per-run errors and appointment facts belong in the private evidence file.
    totals = {key: value for key, value in summary.items() if key != "runs"}
    typer.echo(json.dumps(totals, ensure_ascii=False, indent=2))
    typer.echo(f"Batch evidence: {root}/batch.json")
    if summary["execution_failures"]:
        raise typer.Exit(1)


@app.command("audio-check")
def check_audio(directory: Path, model: str = "base", locale: str = typer.Option(None)):
    """Transcribe saved WAVs with cached weights (requires the audio extra)."""
    try:
        results = audio_check(directory, model, locale)
        typer.echo(
            f"Checked {len(results)} WAVs; {directory}/audio-checks.json (no human listening)"
        )
    except Exception as error:
        typer.echo(f"Audio check failed: {type(error).__name__}", err=True)
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
