"""Local Piper speech synthesis used by the evaluator."""

import asyncio
import io
from pathlib import Path
from typing import Protocol
import wave

from piper_tts import PiperVoice

from sayagain.models import CallerScript, Scenario, SynthesizedUtterance


class SpeechSynthesizer(Protocol):
    """Synthesize audio for caller utterances."""

    async def synthesize(
        self, scenario: Scenario, script: CallerScript
    ) -> list[SynthesizedUtterance]:
        """Return synthesized audio for each utterance."""


class PiperSpeechSynthesizer:
    """Synthesize caller speech with a local Piper voice."""

    def __init__(self, voice_path: str) -> None:
        self._voice_path = Path(voice_path)
        self._voice: PiperVoice | None = None

    async def synthesize(
        self, scenario: Scenario, script: CallerScript
    ) -> list[SynthesizedUtterance]:
        del scenario
        return await asyncio.to_thread(self._synthesize_sync, script)

    def _synthesize_sync(self, script: CallerScript) -> list[SynthesizedUtterance]:
        utterances: list[SynthesizedUtterance] = []
        if self._voice is None:
            self._voice = PiperVoice.load(self._voice_path)
        for text in script.utterances:
            output = io.BytesIO()
            with wave.open(output, "wb") as wav:
                self._voice.synthesize_wav(text, wav)
            audio = output.getvalue()
            with wave.open(io.BytesIO(audio), "rb") as wav:
                sample_rate = wav.getframerate()
                if wav.getnframes() == 0:
                    raise ValueError("Piper returned empty WAV.")
            utterances.append(
                SynthesizedUtterance(
                    text=text,
                    audio=audio,
                    media_type="audio/wav",
                    sample_rate_hz=sample_rate,
                )
            )
        return utterances
