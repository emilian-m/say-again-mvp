"""Command-line interface for scenario evaluation."""

import asyncio
import logging
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from sayagain.runner import run_scenario

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

app = typer.Typer(help="Evaluate voice AI bots with declarative scenarios.")
console = Console()


@app.command()
def run(
    scenario_path: str = typer.Argument(..., help="Path to scenario YAML"),
    endpoint: str = typer.Option(
        "http://127.0.0.1:11434",
        "--endpoint",
        envvar="OLLAMA_HOST",
        help="Ollama server URL",
    ),
    sut_endpoint: str | None = typer.Option(
        None,
        "--sut-endpoint",
        help="Override the scenario's WebSocket SUT endpoint",
    ),
    model: str = typer.Option("qwen2.5:7b", "--model", envvar="OLLAMA_MODEL"),
    piper_voice: str = typer.Option(
        "voices/de_DE-thorsten-medium.onnx", "--piper-voice", envvar="PIPER_VOICE"
    ),
    output_dir: Path = typer.Option(
        Path("results"),
        "--output-dir",
        envvar="OUTPUT_DIR",
        help="Directory for evaluation.json and turn WAV files",
    ),
) -> None:
    """Run evaluation on a scenario."""
    try:
        console.print(f"[dim]Output directory: {output_dir.resolve()}[/dim]")
        report = asyncio.run(
            run_scenario(
                scenario_path,
                endpoint,
                sut_endpoint,
                model,
                piper_voice,
                output_dir,
            )
        )
        _display_report(report)
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


def _display_report(report) -> None:
    """Display evaluation report in the console."""
    console.print(f"\n[bold]Scenario:[/bold] {report.scenario_name}")
    console.print(
        f"[bold]Task completion:[/bold] {report.metrics.task_completion_status}"
    )
    console.print(f"[bold]Iterations:[/bold] {report.metrics.iteration_count}")
    console.print(
        f"[bold]Misunderstood phrases:[/bold] "
        f"{report.metrics.misunderstood_phrase_count}"
    )
    console.print(
        f"[bold]Duration:[/bold] {report.metrics.duration_ms / 1000:.1f}s"
    )

    if report.warnings:
        console.print("\n[yellow]Warnings:[/yellow]")
        for warning in report.warnings:
            console.print(f"  ⚠ {warning}")

    table = Table(title="Evaluation Evidence")
    table.add_column("Metric", style="cyan")
    table.add_column("Evidence", style="dim")
    table.add_row(
        "Task completion",
        "\n".join(report.metrics.task_completion_evidence) or "No evidence",
    )
    table.add_row(
        "Not understood",
        "\n".join(report.metrics.misunderstood_responses or []) or "None",
    )
    console.print(table)

    # Transcript
    console.print("\n[bold]Transcript:[/bold]")
    for turn in report.transcript.turns:
        console.print(f"  {turn.speaker.upper()}: {turn.text}")

    console.print()


if __name__ == "__main__":
    app()
