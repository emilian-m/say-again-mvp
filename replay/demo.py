"""Generate fictional speech locally using the evaluator's existing Piper voice."""
import wave
from pathlib import Path

from piper_tts import PiperVoice, SynthesisConfig

from sayagain.models import EvalReport, TurnEvent

LINES = [
    "Guten Tag! Ich möchte meinen Termin bei Doktor Schneider verschieben.",
    "Gerne. Wann ist Ihr bisheriger Termin?",
    "Am fünfzehnten Januar um halb zehn. Geht es auch um fünfzehn Uhr?",
    "Ja, ich habe Ihren Termin am fünfzehnten Januar auf fünfzehn Uhr verschoben.",
    "Vielen Dank. Auf Wiedersehen!",
    "Sehr gerne. Auf Wiedersehen!",
]


def main():
    directory = Path(".artifacts/replay-demo")
    directory.mkdir(parents=True, exist_ok=True)
    voice = PiperVoice.load("voices/de_DE-thorsten-medium.onnx")
    report = EvalReport(run_id="fictional-demo", run_directory=".", status="completed",
                        stage="finished", configuration={"scripted_demo": True},
                        started_at="2026-01-01T00:00:00Z",
                        caller_prompt_version="demo", judge_prompt_version="demo",
                        scenario_name="Reschedule an appointment")
    elapsed = 0.0
    for i, line in enumerate(LINES):
        bot = i % 2
        filename = f"turn{i // 2 + 1:02}_{'sut' if bot else 'caller'}.wav"
        with wave.open(str(directory / filename), "wb") as out:
            voice.synthesize_wav(line, out, SynthesisConfig(length_scale=0.93 if bot else 1.06))
            duration = out.getnframes() / out.getframerate()
        report.transcript.turns.append(TurnEvent(
            id=f"t{i+1:03}", speaker="bot" if bot else "caller", text=line,
            state="received" if bot else "sent", timestamp_ms=elapsed, audio_file=filename))
        elapsed += duration * 1000
    (directory / "evaluation.json").write_text(report.model_dump_json(), encoding="utf-8")


if __name__ == "__main__":
    main()
