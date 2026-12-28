"""Generate fictional speech locally with verified local Piper voices."""
import argparse
import os
import wave
from pathlib import Path

from piper_tts import PiperVoice, SynthesisConfig

from sayagain.locales import PROFILES
from sayagain.voices import verified_model
from sayagain.models import EvalReport, TurnEvent

LINES = {"en-US": [
    "Hello! I'd like to reschedule my appointment with Doctor Schneider.",
    "Of course. When is your current appointment?",
    "January fifteenth at nine thirty in the morning. Could we move it to three that afternoon?",
    "Yes, your appointment has been moved to January fifteenth at three in the afternoon.",
    "Thank you. Goodbye!",
    "You're welcome. Goodbye!",
], "de-DE": [
    "Guten Tag! Ich möchte meinen Termin bei Doktor Schneider verschieben.",
    "Gerne. Wann ist Ihr bisheriger Termin?",
    "Am fünfzehnten Januar um halb zehn. Geht es auch um fünfzehn Uhr?",
    "Ja, ich habe Ihren Termin am fünfzehnten Januar auf fünfzehn Uhr verschoben.",
    "Vielen Dank. Auf Wiedersehen!",
    "Sehr gerne. Auf Wiedersehen!",
]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--locale", choices=PROFILES, default=os.getenv("DEMO_LOCALE", "en-US"))
    parser.add_argument("--sut-voices", type=Path, default=Path("../say-again-sut-mvp"))
    parser.add_argument("--output-dir", type=Path, default=Path(".artifacts/replay-demo"))
    args = parser.parse_args()
    profile = PROFILES[args.locale]
    directory = args.output_dir
    directory.mkdir(parents=True, exist_ok=True)
    lines = LINES[args.locale]
    filenames = [f"turn{i // 2 + 1:02}_{'sut' if i % 2 else 'caller'}.wav" for i in range(len(lines))]
    for name in [*filenames, "evaluation.json"]:
        if os.path.lexists(directory / name):
            parser.error(f"{directory / name} already exists. Choose another --output-dir.")
    voices = [
        PiperVoice.load(verified_model("voices", profile.caller)),
        PiperVoice.load(verified_model(args.sut_voices, profile.receptionist)),
    ]
    report = EvalReport(run_id="fictional-demo", run_directory=".", status="completed",
                        stage="finished", configuration={"scripted_demo": True, "locale": args.locale},
                        started_at="2026-01-01T00:00:00Z",
                        caller_prompt_version="demo", judge_prompt_version="demo",
                        scenario_name="Reschedule an appointment")
    elapsed = 0.0
    for i, (line, filename) in enumerate(zip(lines, filenames, strict=True)):
        bot = i % 2
        with (directory / filename).open("xb") as file, wave.open(file, "wb") as out:
            voices[bot].synthesize_wav(line, out, SynthesisConfig(length_scale=0.93 if bot else 1.06))
            duration = out.getnframes() / out.getframerate()
        report.transcript.turns.append(TurnEvent(
            id=f"t{i+1:03}", speaker="bot" if bot else "caller", text=line,
            state="received" if bot else "sent", timestamp_ms=elapsed, audio_file=filename))
        elapsed += duration * 1000
    with (directory / "evaluation.json").open("x", encoding="utf-8") as file:
        file.write(report.model_dump_json())


if __name__ == "__main__":
    main()
