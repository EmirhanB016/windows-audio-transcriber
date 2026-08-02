from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Protocol

Source = Literal["system", "microphone"]


@dataclass(frozen=True, slots=True)
class SampleFormat:
    sample_rate: int
    channels: int
    sample_width: int

    @property
    def bytes_per_second(self) -> int:
        return self.sample_rate * self.channels * self.sample_width


@dataclass(frozen=True, slots=True)
class AudioDevice:
    id: int
    name: str
    source: Source
    sample_rate: int
    channels: int
    is_default: bool = False
    host_api: str = "WASAPI"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AudioStream(Protocol):
    sample_format: SampleFormat

    def read(self, frames: int) -> bytes: ...

    def close(self) -> None: ...


class AudioBackend(Protocol):
    def enumerate_devices(self) -> list[AudioDevice]: ...

    def open_input(self, device: AudioDevice, frames_per_buffer: int) -> AudioStream: ...

    def close(self) -> None: ...

