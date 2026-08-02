from __future__ import annotations

import dataclasses
import json
import time
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

from windows_audio_transcriber.config import Language, TranscriptionConfig
from windows_audio_transcriber.errors import (
    GPUUnavailableError,
    ModelDownloadError,
    TranscriptionError,
)

SEGMENT_SCHEMA_VERSION = 2
MODEL_SAMPLE_RATE = 16_000


def _json_safe(value: Any) -> Any:
    if dataclasses.is_dataclass(value):
        return _json_safe(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _looks_like_gpu_runtime_failure(exc: BaseException) -> bool:
    message = str(exc).lower()
    markers = (
        "cuda",
        "cudnn",
        "cublas",
        "gpu",
        "driver",
        "cudart",
        "dll",
        "no kernel image",
    )
    return any(marker in message for marker in markers)


def _looks_like_download_failure(exc: BaseException) -> bool:
    message = str(exc).lower()
    markers = (
        "huggingface",
        "download",
        "connection",
        "timed out",
        "incomplete",
        "snapshot",
        "local_files_only",
        "cache",
    )
    return any(marker in message for marker in markers)


def _decode_model_input(audio_path: str) -> np.ndarray:
    try:
        decoded = decode_audio(audio_path, sampling_rate=MODEL_SAMPLE_RATE)
    except Exception as exc:
        raise TranscriptionError(
            f"Could not decode audio input '{audio_path}' as mono {MODEL_SAMPLE_RATE} Hz "
            f"model audio. Verify that the finalized WAV is readable. Raw audio was "
            f"preserved. Original error: {exc}"
        ) from exc

    normalized = np.asarray(decoded, dtype=np.float32)
    if normalized.ndim != 1:
        raise TranscriptionError(
            f"Audio input '{audio_path}' produced normalized model-input shape "
            f"{normalized.shape}; expected one mono sample axis. Raw audio was preserved."
        )
    if normalized.size == 0:
        raise TranscriptionError(
            f"Audio input '{audio_path}' decoded to an empty normalized model input after "
            f"mono conversion and {MODEL_SAMPLE_RATE} Hz resampling. Verify that the WAV "
            "contains readable PCM frames. Raw audio was preserved."
        )
    if not np.isfinite(normalized).all():
        raise TranscriptionError(
            f"Audio input '{audio_path}' contains non-finite samples after normalization. "
            "Verify or regenerate the WAV before retrying. Raw audio was preserved."
        )
    return np.ascontiguousarray(normalized)


def _vad_speech_regions(
    model_input: np.ndarray, config: TranscriptionConfig
) -> list[dict[str, int]] | None:
    if not config.vad_filter:
        return None
    return get_speech_timestamps(
        model_input,
        VadOptions(**config.vad_parameters()),
        sampling_rate=MODEL_SAMPLE_RATE,
    )


def _filter_segments_to_speech_regions(
    segments: list[dict[str, Any]], speech_regions: list[dict[str, int]] | None
) -> list[dict[str, Any]]:
    if speech_regions is None:
        return segments
    if not speech_regions:
        return []

    filtered: list[dict[str, Any]] = []
    for segment in segments:
        try:
            start_sample = max(0, round(float(segment["start"]) * MODEL_SAMPLE_RATE))
            end_sample = max(start_sample, round(float(segment["end"]) * MODEL_SAMPLE_RATE))
        except (KeyError, TypeError, ValueError):
            filtered.append(segment)
            continue
        if any(
            end_sample > region["start"] and start_sample < region["end"]
            for region in speech_regions
        ):
            filtered.append(segment)
    return filtered


class FasterWhisperTranscriber:
    def __init__(self, config: TranscriptionConfig):
        self.config = config
        try:
            from faster_whisper import WhisperModel
        except (ImportError, OSError) as exc:
            raise TranscriptionError(
                "faster-whisper could not be loaded. Recreate the Python 3.12 x64 "
                "environment and install the pinned dependencies."
            ) from exc
        try:
            self._model = WhisperModel(
                config.model,
                device=config.device,
                compute_type=config.compute_type,
                download_root=(str(config.model_cache) if config.model_cache else None),
                local_files_only=config.local_files_only,
            )
        except Exception as exc:
            if config.device == "cuda" and _looks_like_gpu_runtime_failure(exc):
                raise GPUUnavailableError(
                    "GPU inference could not start. Verify the NVIDIA driver, CUDA 12.8 "
                    "cuBLAS DLLs, and a Blackwell-compatible cuDNN 9.x installation are on PATH. "
                    "For a diagnostic CPU run, explicitly pass '--device cpu --compute-type int8'. "
                    f"Original error: {exc}"
                ) from exc
            if _looks_like_download_failure(exc):
                raise ModelDownloadError(
                    f"Model '{config.model}' is unavailable or its download was interrupted. "
                    "Keep the partial cache, check network and free disk space, then rerun the "
                    f"same command; the model cache will be reused. Original error: {exc}"
                ) from exc
            raise TranscriptionError(
                f"Could not initialize faster-whisper model '{config.model}': {exc}"
            ) from exc

    def transcribe(self, audio_path: str, language: Language) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            model_input = _decode_model_input(audio_path)
            speech_regions = _vad_speech_regions(model_input, self.config)
            generated_segments, info = self._model.transcribe(
                model_input,
                language=language,
                task="transcribe",
                beam_size=self.config.beam_size,
                vad_filter=self.config.vad_filter,
                vad_parameters=self.config.vad_parameters(),
                condition_on_previous_text=self.config.condition_on_previous_text,
                no_speech_threshold=self.config.no_speech_threshold,
                log_prob_threshold=self.config.log_prob_threshold,
                compression_ratio_threshold=self.config.compression_ratio_threshold,
                repetition_penalty=self.config.repetition_penalty,
                no_repeat_ngram_size=self.config.no_repeat_ngram_size,
                initial_prompt=self.config.initial_prompt,
                # M0 needs segment timestamps, not word alignment. Requesting word
                # timestamps also exposes faster-whisper 1.2.1 to an empty-alignment
                # NumPy indexing failure on valid audio with some silence/tail shapes.
                word_timestamps=False,
            )
            generated = [_json_safe(segment) for segment in generated_segments]
            segments = _filter_segments_to_speech_regions(generated, speech_regions)
        except TranscriptionError:
            raise
        except Exception as exc:
            if self.config.device == "cuda" and _looks_like_gpu_runtime_failure(exc):
                raise GPUUnavailableError(
                    "GPU transcription failed. Check CUDA/cuDNN DLL visibility and GPU memory. "
                    f"Raw audio was preserved. Original error: {exc}"
                ) from exc
            if _looks_like_download_failure(exc):
                raise ModelDownloadError(
                    "The model download appears incomplete. Free disk space if needed and rerun; "
                    f"the existing cache will be reused. Original error: {exc}"
                ) from exc
            raise TranscriptionError(
                f"Transcription failed for '{audio_path}'. Raw audio was preserved: {exc}"
            ) from exc
        return {
            "schema_version": SEGMENT_SCHEMA_VERSION,
            "audio_path": str(Path(audio_path).resolve()),
            "language": language,
            "settings": {
                **self.config.to_dict(),
                "word_timestamps": False,
                "model_sample_rate": MODEL_SAMPLE_RATE,
            },
            "runtime_versions": runtime_versions(),
            "duration_seconds": time.perf_counter() - started,
            "model_info": _json_safe(info),
            "segments": segments,
            "preprocessing": {
                "normalized_shape": list(model_input.shape),
                "normalized_dtype": str(model_input.dtype),
                "vad_speech_regions": (
                    None
                    if speech_regions is None
                    else [
                        {
                            "start": region["start"] / MODEL_SAMPLE_RATE,
                            "end": region["end"] / MODEL_SAMPLE_RATE,
                        }
                        for region in speech_regions
                    ]
                ),
                "generated_segment_count": len(generated),
                "retained_segment_count": len(segments),
            },
        }


def runtime_versions() -> dict[str, str | None]:
    values: dict[str, str | None] = {}
    for distribution in ("faster-whisper", "ctranslate2", "av", "tokenizers"):
        try:
            values[distribution] = metadata.version(distribution)
        except metadata.PackageNotFoundError:
            values[distribution] = None
    return values


def write_segment_json(path: Path, result: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        temporary.replace(path)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise TranscriptionError(f"Cannot write raw segment JSON '{path}': {exc}") from exc
