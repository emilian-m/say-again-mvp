"""Cancellable, bounded WAV/Ogg Opus conversion."""

from sayagain.runtime import command


class AudioCodecError(RuntimeError):
    pass


async def wav_to_opus(audio: bytes) -> bytes:
    return await _convert(
        audio,
        [
            "-f",
            "wav",
            "-i",
            "pipe:0",
            "-vn",
            "-c:a",
            "libopus",
            "-application",
            "voip",
            "-b:a",
            "24k",
            "-f",
            "ogg",
            "pipe:1",
        ],
    )


async def opus_to_wav(audio: bytes) -> bytes:
    if not audio.startswith(b"OggS") or b"OpusHead" not in audio[:256]:
        raise AudioCodecError("Expected Ogg Opus audio")
    return await _convert(
        audio,
        [
            "-f",
            "ogg",
            "-i",
            "pipe:0",
            "-vn",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "wav",
            "pipe:1",
        ],
    )


async def _convert(audio, args):
    try:
        out = await command(["ffmpeg", "-hide_banner", "-loglevel", "error", *args], audio, 15)
    except (OSError, RuntimeError) as error:
        raise AudioCodecError(str(error)) from error
    if not out:
        raise AudioCodecError("FFmpeg produced no audio")
    return out
