from __future__ import annotations

import wave
from dataclasses import asdict, dataclass
from pathlib import Path

from windows_audio_transcriber.errors import CaptureError


@dataclass(frozen=True, slots=True)
class WavMetadata:
    path: str
    compression: str
    sample_rate: int
    channels: int
    sample_width: int
    frame_count: int
    duration_seconds: float
    file_size_bytes: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def validate_pcm_wav(path: Path) -> WavMetadata:
    try:
        with wave.open(str(path), "rb") as wav:
            compression = wav.getcomptype()
            sample_rate = wav.getframerate()
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            frame_count = wav.getnframes()
            if compression != "NONE":
                raise CaptureError(f"'{path}' is not an uncompressed PCM WAV file.")
            if min(sample_rate, channels, sample_width, frame_count) <= 0:
                raise CaptureError(f"'{path}' has invalid or empty WAV metadata.")
            probe = wav.readframes(min(frame_count, 64))
            if not probe:
                raise CaptureError(f"'{path}' contains no readable PCM frames.")
    except (OSError, wave.Error) as exc:
        raise CaptureError(f"Cannot open PCM WAV '{path}': {exc}") from exc
    return WavMetadata(
        path=str(path.resolve()),
        compression=compression,
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
        frame_count=frame_count,
        duration_seconds=frame_count / sample_rate,
        file_size_bytes=path.stat().st_size,
    )
