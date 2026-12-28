"""Local Piper synthesis in a cancellable process, preserving actual TTS input."""

import io
import sys
import wave
from pathlib import Path
from typing import Protocol
from piper_tts import PiperVoice
from sayagain.models import CallerScript, Scenario, SynthesizedUtterance
from sayagain.runtime import command
from sayagain.speech_text import normalize_speech


class SpeechSynthesizer(Protocol):
    async def synthesize(
        self, scenario: Scenario, script: CallerScript
    ) -> list[SynthesizedUtterance]: ...


class PiperSpeechSynthesizer:
    def __init__(self, voice_path: str):
        self.voice_path = str(Path(voice_path).resolve())

    def tts_text(self, text: str, locale="de-DE") -> str:
        return normalize_speech(text, locale)

    async def synthesize(self, scenario: Scenario, script: CallerScript):
        result = []
        for text in script.utterances:
            spoken = self.tts_text(text, scenario.locale)
            audio = await command(
                [sys.executable, "-m", "sayagain.speech", self.voice_path], spoken.encode(), 60
            )
            with wave.open(io.BytesIO(audio), "rb") as wav:
                if not wav.getnframes():
                    raise ValueError("Piper returned empty WAV")
                rate = wav.getframerate()
            result.append(
                SynthesizedUtterance(
                    text=text,
                    audio=audio,
                    media_type="audio/wav",
                    sample_rate_hz=rate,
                    tts_input_text=spoken,
                )
            )
        return result


if __name__ == "__main__":
    voice = PiperVoice.load(sys.argv[1])
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        voice.synthesize_wav(sys.stdin.read(), wav)
    sys.stdout.buffer.write(out.getvalue())
