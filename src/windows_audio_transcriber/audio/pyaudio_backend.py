from __future__ import annotations

import platform
from typing import Any

from windows_audio_transcriber.audio.base import AudioDevice, AudioStream, SampleFormat
from windows_audio_transcriber.errors import AudioDeviceError, CaptureError


class _PyAudioStream:
    def __init__(self, stream: Any, sample_format: SampleFormat):
        self._stream = stream
        self.sample_format = sample_format

    def read(self, frames: int) -> bytes:
        try:
            return self._stream.read(frames, exception_on_overflow=True)
        except OSError as exc:
            raise CaptureError(
                "Audio input overflowed or the selected device stopped responding. "
                "Close high-load applications, reselect the device, and retry."
            ) from exc

    def close(self) -> None:
        try:
            if self._stream.is_active():
                self._stream.stop_stream()
        finally:
            self._stream.close()


class PyAudioWASAPIBackend:
    """PyAudioWPatch adapter. No other layer imports the native library."""

    def __init__(self) -> None:
        if platform.system() != "Windows":
            raise AudioDeviceError(
                "Real audio capture requires Windows 10 or 11 with WASAPI. "
                "Use the fake backend only for automated tests."
            )
        try:
            import pyaudiowpatch as pyaudio
        except (ImportError, OSError) as exc:
            raise AudioDeviceError(
                "PyAudioWPatch could not be loaded. Activate the Python 3.12 x64 "
                "environment and run 'python -m pip install -e .'."
            ) from exc
        self._pyaudio_module = pyaudio
        self._audio = pyaudio.PyAudio()
        self._devices: dict[int, dict[str, Any]] = {}

    def _host_api_name(self, info: dict[str, Any]) -> str:
        try:
            host_api = self._audio.get_host_api_info_by_index(int(info["hostApi"]))
            return str(host_api.get("name", "Unknown"))
        except (OSError, KeyError, TypeError, ValueError):
            return "Unknown"

    def enumerate_devices(self) -> list[AudioDevice]:
        devices: list[AudioDevice] = []
        default_loopback_index: int | None = None
        default_microphone_index: int | None = None
        try:
            default_loopback_index = int(
                self._audio.get_default_wasapi_loopback()["index"]
            )
        except (OSError, KeyError, TypeError, ValueError):
            pass
        try:
            default_microphone_index = int(
                self._audio.get_default_input_device_info()["index"]
            )
        except (OSError, KeyError, TypeError, ValueError):
            pass

        try:
            loopbacks = list(self._audio.get_loopback_device_info_generator())
        except OSError as exc:
            raise AudioDeviceError(
                "WASAPI loopback enumeration failed. Ensure an enabled playback "
                "device exists and Windows Audio is running."
            ) from exc

        for info in loopbacks:
            index = int(info["index"])
            channels = int(info.get("maxInputChannels", 0))
            if channels < 1:
                continue
            self._devices[index] = info
            devices.append(
                AudioDevice(
                    id=index,
                    name=str(info.get("name", f"Loopback {index}")),
                    source="system",
                    sample_rate=int(info["defaultSampleRate"]),
                    channels=channels,
                    is_default=index == default_loopback_index,
                    host_api=self._host_api_name(info),
                )
            )

        for info in self._audio.get_device_info_generator():
            index = int(info["index"])
            channels = int(info.get("maxInputChannels", 0))
            if channels < 1 or bool(info.get("isLoopbackDevice", False)):
                continue
            self._devices[index] = info
            devices.append(
                AudioDevice(
                    id=index,
                    name=str(info.get("name", f"Microphone {index}")),
                    source="microphone",
                    sample_rate=int(info["defaultSampleRate"]),
                    channels=channels,
                    is_default=index == default_microphone_index,
                    host_api=self._host_api_name(info),
                )
            )
        return devices

    def open_input(self, device: AudioDevice, frames_per_buffer: int) -> AudioStream:
        if device.id not in self._devices:
            self.enumerate_devices()
        if device.id not in self._devices:
            raise AudioDeviceError(
                f"Audio device {device.id} is no longer available. Run 'wat-m0 devices' "
                "and select a current device ID."
            )
        sample_format = SampleFormat(
            sample_rate=device.sample_rate,
            channels=device.channels,
            sample_width=self._audio.get_sample_size(self._pyaudio_module.paInt16),
        )
        try:
            stream = self._audio.open(
                format=self._pyaudio_module.paInt16,
                channels=sample_format.channels,
                rate=sample_format.sample_rate,
                input=True,
                input_device_index=device.id,
                frames_per_buffer=frames_per_buffer,
            )
        except OSError as exc:
            raise AudioDeviceError(
                f"Could not open {device.source} device {device.id} ({device.name}). "
                "The format may be unsupported or another application may hold the device."
            ) from exc
        return _PyAudioStream(stream, sample_format)

    def close(self) -> None:
        self._audio.terminate()
