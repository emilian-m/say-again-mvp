"""Package a sanitized feasibility export or fictional scripted fixture for offline use."""
import argparse
import base64
import html
import json
from pathlib import Path

from replay.__main__ import THEME_INIT, build_timeline, is_scripted, read_report, render

ROOT = Path(__file__).resolve().parents[1]


def dashboard_input(report):
    # Positive field list: never serialize arbitrary configuration, paths or diagnostics.
    data = report.model_dump(include={
        "schema_version": True, "run_id": True, "started_at": True, "ended_at": True,
        "stage": True, "status": True, "scenario_name": True,
        "metrics": {"task_completion_status", "task_completion_evidence",
                    "task_completion_turn_ids", "duration_ms", "judge_duration_ms",
                    "total_duration_ms", "iteration_count", "misunderstood_phrase_count"},
        "transcript": {"turns": {"__all__": {"id", "speaker", "text", "timestamp_ms", "state",
                                              "sut_transcription"}}},
    })
    if "iteration_count" not in report.metrics.model_fields_set:
        data["metrics"].pop("iteration_count", None)
    if report.error:
        data["error"] = "Evaluation error"
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    if len(payload.encode()) > 2 * 1024 * 1024:
        raise ValueError("Dashboard input exceeds adapter limit")
    return payload


def bundle(directory):
    report = read_report(directory)
    if report.run_directory != "." or report.configuration not in (
        {}, {"scripted_demo": True}, {"scripted_demo": True, "locale": "en-US"},
        {"scripted_demo": True, "locale": "de-DE"},
    ):
        raise ValueError("Expected sanitized export")
    offset = 1 if is_scripted(report) else 0
    for index, turn in enumerate(report.transcript.turns):
        role = "caller" if turn.speaker == "caller" else "sut"
        expected = f"turn{index // 2 + offset:02}_{role}.wav"
        if turn.audio_file and turn.audio_file != expected:
            turn.audio_file = None
    timeline = build_timeline(directory, report, synthetic=True)
    timeline["bundle"] = True
    player = html.escape(render(timeline), quote=True)
    payload = dashboard_input(report)
    build = ROOT / ".artifacts/offline"
    script = (build / "dashboard.js").read_text(encoding="utf-8")
    style = (build / "dashboard.css").read_text(encoding="utf-8")
    notices = (build / "third-party-licenses.txt").read_text(encoding="utf-8")
    if not notices.strip():
        raise ValueError("Missing frontend license texts")
    for name in ("say-again-logo.png", "say-again-character.png"):
        image = (ROOT / "assets/branding" / name).read_bytes()
        uri = "data:image/png;base64," + base64.b64encode(image).decode()
        script = script.replace("/" + name, uri)
        style = style.replace("/" + name, uri)
    if "</script" in script.lower() or "</style" in style.lower():
        raise ValueError("Unsafe inline build")
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src about:; media-src data:; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Say-again · Conversation and results</title>
{THEME_INIT}
<style>{style}
body{{margin:0}} #replay{{position:fixed;inset:0;width:100%;height:100%;border:0;background:var(--bg)}}
#root[hidden] + details{{display:none}}
details{{padding:1rem 4%;background:var(--panel)}}
@media(min-width:901px){{details{{margin-left:235px}}}}
summary{{cursor:pointer;color:var(--accent);text-align:center}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;max-width:90ch;margin:1rem auto}}
@keyframes dashboard-in{{from{{opacity:0}}to{{opacity:1}}}}
@media (prefers-reduced-motion: no-preference){{
  #root:not([hidden]), #replay:not([hidden]){{animation:dashboard-in 200ms ease-out}}
}}</style>
<body><iframe id="replay" title="Conversation replay" srcdoc="{player}"></iframe>
<div id="root" hidden tabindex="-1"></div>
<details><summary>Third-party licenses</summary><pre>{html.escape(notices)}</pre></details>
<script type="application/json" id="evaluation" data-scripted="{str(timeline['demo']).lower()}" data-locale="{timeline['locale']}">{payload}</script>
<script>{script}</script></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".artifacts/say-again-demo.html"))
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".html":
            raise ValueError("Expected HTML output")
        page = bundle(args.directory)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(page)
    except (OSError, ValueError, RecursionError):
        parser.error("Check sanitized input, offline build and unused HTML output path")
