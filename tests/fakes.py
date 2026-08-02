from __future__ import annotations

import struct
import time
from pathlib import Path
from typing import Any

from windows_audio_transcriber.audio.base import AudioDevice, SampleFormat


class FakeStream:
    def __init__(self, value: int, sample_format: SampleFormat):
        self.value = value
        self.sample_format = sample_format
        self.closed = False

    def read(self, frames: int) -> bytes:
        time.sleep(0.001)
        sample = struct.pack("<h", self.value)
        return sample * frames * self.sample_format.channels

    def close(self) -> None:
        self.closed = True


class FakeAudioBackend:
    def __init__(self) -> None:
        self.devices = [
            AudioDevice(10, "Synthetic Loopback", "system", 16_000, 2, True),
            AudioDevice(20, "Synthetic Microphone", "microphone", 16_000, 1, True),
        ]
        self.streams: list[FakeStream] = []
        self.closed = False

    def enumerate_devices(self) -> list[AudioDevice]:
        return list(self.devices)

    def open_input(self, device: AudioDevice, frames_per_buffer: int) -> FakeStream:
        stream = FakeStream(
            1200 if device.source == "system" else -1200,
            SampleFormat(device.sample_rate, device.channels, 2),
        )
        self.streams.append(stream)
        return stream

    def close(self) -> None:
        self.closed = True


class FakeTranscriber:
    def transcribe(self, audio_path: str, language: str) -> dict[str, Any]:
        source = "microphone" if "microphone" in Path(audio_path).name else "system"
        if source == "system":
            segments = [
                {"id": 0, "start": 0.0, "end": 0.25, "text": "Hello world."},
                {"id": 1, "start": 0.30, "end": 0.50, "text": "System continues."},
            ]
        else:
            segments = [
                {"id": 0, "start": 0.10, "end": 0.20, "text": "Merhaba dünya."}
            ]
        return {
            "schema_version": 1,
            "audio_path": audio_path,
            "language": language,
            "settings": {"fake": True},
            "runtime_versions": {},
            "duration_seconds": 0.001,
            "model_info": {},
            "segments": segments,
        }

