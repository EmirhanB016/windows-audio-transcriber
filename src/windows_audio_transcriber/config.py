from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from pathlib import Path
from typing import Any, Literal

from windows_audio_transcriber.errors import ConfigurationError

Language = Literal["en", "tr"]
ModelName = Literal["large-v3", "turbo"]
ComputeDevice = Literal["cuda", "cpu"]

SUPPORTED_LANGUAGES = ("en", "tr")
SUPPORTED_MODELS = ("large-v3", "turbo")


@dataclass(frozen=True, slots=True)
class RecordingConfig:
    output_root: Path
    system_device_id: int
    system_language: Language
    microphone_enabled: bool = False
    microphone_device_id: int | None = None
    microphone_language: Language = "tr"
    duration_seconds: float | None = None
    frames_per_buffer: int = 1024
    minimum_free_bytes: int = 256 * 1024 * 1024

    def __post_init__(self) -> None:
        if self.system_device_id < 0:
            raise ConfigurationError("System loopback device ID must be non-negative.")
        if self.system_language not in SUPPORTED_LANGUAGES:
            raise ConfigurationError("System language must be 'en' or 'tr'.")
        if self.microphone_language not in SUPPORTED_LANGUAGES:
            raise ConfigurationError("Microphone language must be 'en' or 'tr'.")
        if self.microphone_enabled and self.microphone_device_id is None:
            raise ConfigurationError(
                "Microphone recording is enabled, but no microphone device was selected."
            )
        if not self.microphone_enabled and self.microphone_device_id is not None:
            raise ConfigurationError(
                "A microphone device was supplied while microphone recording is disabled."
            )
        if self.duration_seconds is not None and self.duration_seconds <= 0:
            raise ConfigurationError("Recording duration must be greater than zero.")
        if self.frames_per_buffer <= 0:
            raise ConfigurationError("Frames per buffer must be greater than zero.")
        if self.minimum_free_bytes < 0:
            raise ConfigurationError("Minimum free disk space cannot be negative.")

    def to_manifest_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["output_root"] = str(self.output_root.resolve())
        return value


@dataclass(frozen=True, slots=True)
class TranscriptionConfig:
    model: ModelName
    device: ComputeDevice = "cuda"
    compute_type: str = "float16"
    beam_size: int = 5
    vad_filter: bool = True
    vad_threshold: float = 0.5
    vad_neg_threshold: float | None = 0.35
    vad_min_speech_duration_ms: int = 250
    vad_min_silence_duration_ms: int = 500
    vad_speech_pad_ms: int = 400
    condition_on_previous_text: bool = False
    no_speech_threshold: float | None = 0.6
    log_prob_threshold: float | None = -1.0
    compression_ratio_threshold: float | None = 2.4
    repetition_penalty: float = 1.0
    no_repeat_ngram_size: int = 0
    initial_prompt: str | None = None
    model_cache: Path | None = None
    local_files_only: bool = False

    def __post_init__(self) -> None:
        if self.model not in SUPPORTED_MODELS:
            raise ConfigurationError("Model must be 'large-v3' or 'turbo'.")
        if self.device not in ("cuda", "cpu"):
            raise ConfigurationError("Inference device must be 'cuda' or 'cpu'.")
        if self.beam_size < 1:
            raise ConfigurationError("Beam size must be at least 1.")
        for name, value in (
            ("VAD threshold", self.vad_threshold),
            ("VAD negative threshold", self.vad_neg_threshold),
            ("No-speech threshold", self.no_speech_threshold),
        ):
            if value is not None and (not math.isfinite(value) or not 0 <= value <= 1):
                raise ConfigurationError(f"{name} must be between 0 and 1.")
        for name, value in (
            ("VAD minimum speech duration", self.vad_min_speech_duration_ms),
            ("VAD minimum silence duration", self.vad_min_silence_duration_ms),
            ("VAD speech padding", self.vad_speech_pad_ms),
            ("No-repeat n-gram size", self.no_repeat_ngram_size),
        ):
            if value < 0:
                raise ConfigurationError(f"{name} cannot be negative.")
        if not math.isfinite(self.repetition_penalty) or self.repetition_penalty <= 0:
            raise ConfigurationError("Repetition penalty must be greater than zero.")
        if self.log_prob_threshold is not None and not math.isfinite(
            self.log_prob_threshold
        ):
            raise ConfigurationError("Log-probability threshold must be finite.")
        if self.compression_ratio_threshold is not None and (
            not math.isfinite(self.compression_ratio_threshold)
            or self.compression_ratio_threshold <= 0
        ):
            raise ConfigurationError(
                "Compression-ratio threshold must be greater than zero."
            )

    def vad_parameters(self) -> dict[str, float | int | None]:
        return {
            "threshold": self.vad_threshold,
            "neg_threshold": self.vad_neg_threshold,
            "min_speech_duration_ms": self.vad_min_speech_duration_ms,
            "min_silence_duration_ms": self.vad_min_silence_duration_ms,
            "speech_pad_ms": self.vad_speech_pad_ms,
        }

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["model_cache"] = (
            str(self.model_cache.resolve()) if self.model_cache is not None else None
        )
        return value
