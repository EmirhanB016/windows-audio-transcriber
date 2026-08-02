from __future__ import annotations

import shutil
import threading
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from windows_audio_transcriber.audio.base import AudioBackend, AudioDevice, SampleFormat, Source
from windows_audio_transcriber.errors import CaptureError, DiskSpaceError


@dataclass(slots=True)
class CaptureStats:
    source: Source
    device: dict[str, object]
    sample_format: dict[str, int]
    started_monotonic_ns: int | None = None
    stopped_monotonic_ns: int | None = None
    blocks_received: int = 0
    blocks_written: int = 0
    frames_written: int = 0
    missing_or_overflowed_blocks: int = 0
    bytes_written: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def required_disk_bytes(
    devices: list[AudioDevice], duration_seconds: float | None, reserve_bytes: int
) -> int:
    duration = duration_seconds if duration_seconds is not None else 60.0
    pcm_bytes = sum(device.sample_rate * device.channels * 2 for device in devices)
    return int(pcm_bytes * duration * 1.10) + reserve_bytes


def ensure_disk_space(path: Path, required_bytes: int) -> None:
    try:
        free = shutil.disk_usage(path).free
    except OSError as exc:
        raise DiskSpaceError(f"Cannot inspect free disk space for '{path}': {exc}") from exc
    if free < required_bytes:
        required_gib = required_bytes / (1024**3)
        free_gib = free / (1024**3)
        raise DiskSpaceError(
            f"Insufficient disk space in '{path}'. Need approximately {required_gib:.2f} GiB "
            f"including the safety reserve, but only {free_gib:.2f} GiB is free."
        )


class _CaptureWorker(threading.Thread):
    def __init__(
        self,
        backend: AudioBackend,
        device: AudioDevice,
        output_path: Path,
        frames_per_buffer: int,
        start_event: threading.Event,
        stop_event: threading.Event,
    ) -> None:
        super().__init__(name=f"capture-{device.source}", daemon=False)
        self.backend = backend
        self.device = device
        self.output_path = output_path
        self.frames_per_buffer = frames_per_buffer
        self.start_event = start_event
        self.stop_event = stop_event
        self.ready_event = threading.Event()
        self.stats = CaptureStats(
            source=device.source,
            device=device.to_dict(),
            sample_format={},
        )

    def run(self) -> None:
        stream = None
        wav = None
        try:
            stream = self.backend.open_input(self.device, self.frames_per_buffer)
            sample_format: SampleFormat = stream.sample_format
            self.stats.sample_format = asdict(sample_format)
            wav = wave.open(str(self.output_path), "wb")
            wav.setnchannels(sample_format.channels)
            wav.setsampwidth(sample_format.sample_width)
            wav.setframerate(sample_format.sample_rate)
            self.ready_event.set()
            self.start_event.wait()
            self.stats.started_monotonic_ns = time.monotonic_ns()
            while not self.stop_event.is_set():
                try:
                    block = stream.read(self.frames_per_buffer)
                    self.stats.blocks_received += 1
                except CaptureError:
                    self.stats.missing_or_overflowed_blocks += 1
                    raise
                wav.writeframesraw(block)
                frame_width = sample_format.channels * sample_format.sample_width
                frames = len(block) // frame_width
                self.stats.blocks_written += 1
                self.stats.frames_written += frames
                self.stats.bytes_written += len(block)
            self.stats.stopped_monotonic_ns = time.monotonic_ns()
        except Exception as exc:  # worker forwards a safe summary to the coordinator
            self.stats.error = str(exc)
            self.stop_event.set()
        finally:
            self.ready_event.set()
            if wav is not None:
                wav.close()
            if stream is not None:
                stream.close()


class CaptureCoordinator:
    """Coordinates independent system/microphone workers without mixing buffers."""

    def __init__(self, backend: AudioBackend, frames_per_buffer: int = 1024) -> None:
        self.backend = backend
        self.frames_per_buffer = frames_per_buffer

    def record(
        self,
        channels: list[tuple[AudioDevice, Path]],
        duration_seconds: float | None,
        checkpoint: Callable[[dict[Source, CaptureStats]], None] | None = None,
        checkpoint_seconds: float = 1.0,
    ) -> dict[Source, CaptureStats]:
        if not channels:
            raise CaptureError("No audio channels were selected for recording.")
        start_event = threading.Event()
        stop_event = threading.Event()
        workers = [
            _CaptureWorker(
                self.backend,
                device,
                output,
                self.frames_per_buffer,
                start_event,
                stop_event,
            )
            for device, output in channels
        ]
        for worker in workers:
            worker.output_path.parent.mkdir(parents=True, exist_ok=True)
            worker.start()
        for worker in workers:
            if not worker.ready_event.wait(timeout=15):
                stop_event.set()
                self._join(workers)
                raise CaptureError(f"Timed out opening {worker.device.source} audio device.")
        opening_errors = [worker.stats.error for worker in workers if worker.stats.error]
        if opening_errors:
            stop_event.set()
            start_event.set()
            self._join(workers)
            raise CaptureError("Could not start recording: " + "; ".join(opening_errors))

        started = time.monotonic()
        start_event.set()
        next_checkpoint = started + checkpoint_seconds
        try:
            while not stop_event.is_set():
                now = time.monotonic()
                if duration_seconds is not None and now - started >= duration_seconds:
                    break
                if checkpoint is not None and now >= next_checkpoint:
                    checkpoint({worker.device.source: worker.stats for worker in workers})
                    next_checkpoint = now + checkpoint_seconds
                stop_event.wait(timeout=0.05)
        except KeyboardInterrupt:
            # Ctrl+C is the M0 CLI's normal "finish recording" command.
            pass
        finally:
            stop_event.set()
            self._join(workers)

        stats = {worker.device.source: worker.stats for worker in workers}
        if checkpoint is not None:
            checkpoint(stats)
        errors = [value.error for value in stats.values() if value.error]
        if errors:
            raise CaptureError("Recording failed: " + "; ".join(errors))
        return stats

    @staticmethod
    def _join(workers: list[_CaptureWorker]) -> None:
        for worker in workers:
            worker.join(timeout=15)
        still_running = [worker.device.source for worker in workers if worker.is_alive()]
        if still_running:
            raise CaptureError(
                "Audio workers did not stop cleanly: " + ", ".join(still_running)
            )
