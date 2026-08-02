import wave
from pathlib import Path

import numpy as np
import pytest

from windows_audio_transcriber.config import TranscriptionConfig
from windows_audio_transcriber.errors import GPUUnavailableError, TranscriptionError
from windows_audio_transcriber.transcription.faster_whisper_adapter import (
    FasterWhisperTranscriber,
)


def test_failure_while_consuming_segment_generator_is_not_hidden(monkeypatch) -> None:
    monkeypatch.setattr(
        "windows_audio_transcriber.transcription.faster_whisper_adapter.decode_audio",
        lambda *_args, **_kwargs: np.ones(16_000, dtype=np.float32),
    )

    class LazyFailureModel:
        def transcribe(self, *_args, **_kwargs):
            def segments():
                raise RuntimeError("Library cublas64_12.dll is not found")
                yield  # pragma: no cover - makes this a generator

            return segments(), {"language": "tr"}

    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = TranscriptionConfig(model="turbo", vad_filter=False)
    transcriber._model = LazyFailureModel()

    with pytest.raises(GPUUnavailableError, match="cublas64_12"):
        transcriber.transcribe("permissioned.wav", "tr")


def _write_stereo_wav_with_silent_tail(path: Path) -> None:
    sample_rate = 48_000
    frame_count = sample_rate
    samples = np.zeros((frame_count, 2), dtype=np.int16)
    active_frames = sample_rate // 4
    phase = np.arange(active_frames, dtype=np.float64)
    tone = (np.sin(2 * np.pi * 440 * phase / sample_rate) * 4_000).astype(np.int16)
    samples[:active_frames, 0] = tone
    samples[:active_frames, 1] = tone
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(samples.tobytes())


def _write_stereo_regions_wav(
    path: Path, duration_seconds: float, active_regions: list[tuple[float, float]]
) -> None:
    sample_rate = 48_000
    frame_count = round(duration_seconds * sample_rate)
    samples = np.zeros((frame_count, 2), dtype=np.int16)
    for start, end in active_regions:
        start_frame = round(start * sample_rate)
        end_frame = round(end * sample_rate)
        phase = np.arange(end_frame - start_frame, dtype=np.float64)
        tone = (np.sin(2 * np.pi * 220 * phase / sample_rate) * 4_000).astype(
            np.int16
        )
        samples[start_frame:end_frame, 0] = tone
        samples[start_frame:end_frame, 1] = tone
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(samples.tobytes())


class SyntheticSegmentModel:
    def __init__(self, segments):
        self.segments = segments
        self.received_audio = None
        self.received_options = None

    def transcribe(self, audio, *_args, **kwargs):
        self.received_audio = audio
        self.received_options = kwargs
        return iter(self.segments), {"language": "tr", "duration": len(audio) / 16_000}


def test_stereo_audio_with_silent_tail_uses_validated_mono_input_without_word_alignment(
    tmp_path: Path,
) -> None:
    audio_path = tmp_path / "synthetic_tail.wav"
    _write_stereo_wav_with_silent_tail(audio_path)

    class EmptyWordAlignmentFailureModel:
        def transcribe(self, audio, *_args, **kwargs):
            assert audio.dtype == np.float32
            assert audio.shape == (16_000,)
            assert kwargs["vad_filter"] is False
            if kwargs["word_timestamps"]:
                raise IndexError(
                    "boolean index did not match indexed array along axis 0"
                )
            return iter([{"id": 0, "start": 0.0, "end": 0.25, "text": "ok"}]), {
                "language": "tr"
            }

    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = TranscriptionConfig(model="turbo", vad_filter=False)
    transcriber._model = EmptyWordAlignmentFailureModel()

    result = transcriber.transcribe(str(audio_path), "tr")

    assert len(result["segments"]) == 1
    assert result["settings"]["word_timestamps"] is False
    assert result["settings"]["model_sample_rate"] == 16_000


def test_empty_normalized_audio_has_actionable_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "windows_audio_transcriber.transcription.faster_whisper_adapter.decode_audio",
        lambda *_args, **_kwargs: np.array([], dtype=np.float32),
    )

    class ModelMustNotRun:
        def transcribe(self, *_args, **_kwargs):  # pragma: no cover - safety assertion
            raise AssertionError("model should not receive empty audio")

    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = TranscriptionConfig(model="turbo")
    transcriber._model = ModelMustNotRun()

    with pytest.raises(
        TranscriptionError,
        match="empty normalized model input.*readable PCM frames",
    ):
        transcriber.transcribe("empty.wav", "tr")


def test_complete_stereo_silence_returns_zero_segments_and_filters_repeated_hallucinations(
    monkeypatch, tmp_path: Path
) -> None:
    audio_path = tmp_path / "complete_silence_48k_stereo.wav"
    _write_stereo_regions_wav(audio_path, 2.0, [])
    monkeypatch.setattr(
        "windows_audio_transcriber.transcription.faster_whisper_adapter.get_speech_timestamps",
        lambda *_args, **_kwargs: [],
    )
    model = SyntheticSegmentModel(
        [
            {
                "id": 0,
                "start": 0.0,
                "end": 1.0,
                "text": "synthetic repeated text",
                "avg_logprob": -1.5,
                "no_speech_prob": 0.9,
            },
            {
                "id": 1,
                "start": 1.0,
                "end": 2.0,
                "text": "synthetic repeated text",
                "avg_logprob": -1.6,
                "no_speech_prob": 0.95,
            },
        ]
    )
    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = TranscriptionConfig(model="turbo", vad_filter=True)
    transcriber._model = model

    result = transcriber.transcribe(str(audio_path), "tr")

    assert model.received_audio.shape == (32_000,)
    assert result["segments"] == []
    assert result["preprocessing"]["generated_segment_count"] == 2
    assert result["preprocessing"]["retained_segment_count"] == 0
    assert result["preprocessing"]["vad_speech_regions"] == []


def test_speech_followed_by_long_silent_tail_drops_only_tail_segment(
    monkeypatch, tmp_path: Path
) -> None:
    audio_path = tmp_path / "speech_then_silence.wav"
    _write_stereo_regions_wav(audio_path, 3.0, [(0.2, 0.7)])
    monkeypatch.setattr(
        "windows_audio_transcriber.transcription.faster_whisper_adapter.get_speech_timestamps",
        lambda *_args, **_kwargs: [{"start": 1_600, "end": 12_800}],
    )
    model = SyntheticSegmentModel(
        [
            {"id": 0, "start": 0.2, "end": 0.7, "text": "real speech"},
            {"id": 1, "start": 2.0, "end": 2.9, "text": "tail hallucination"},
        ]
    )
    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = TranscriptionConfig(model="turbo", vad_filter=True)
    transcriber._model = model

    result = transcriber.transcribe(str(audio_path), "tr")

    assert [segment["text"] for segment in result["segments"]] == ["real speech"]


def test_several_short_speech_regions_preserve_each_region_and_drop_silence(
    monkeypatch, tmp_path: Path
) -> None:
    audio_path = tmp_path / "separated_regions.wav"
    active_regions = [(0.1, 0.3), (0.8, 1.0), (1.5, 1.7)]
    _write_stereo_regions_wav(audio_path, 2.0, active_regions)
    speech_regions = [
        {"start": round(start * 16_000), "end": round(end * 16_000)}
        for start, end in active_regions
    ]
    monkeypatch.setattr(
        "windows_audio_transcriber.transcription.faster_whisper_adapter.get_speech_timestamps",
        lambda *_args, **_kwargs: speech_regions,
    )
    model = SyntheticSegmentModel(
        [
            {"id": 0, "start": 0.1, "end": 0.3, "text": "one"},
            {"id": 1, "start": 0.4, "end": 0.7, "text": "silence one"},
            {"id": 2, "start": 0.8, "end": 1.0, "text": "two"},
            {"id": 3, "start": 1.1, "end": 1.4, "text": "silence two"},
            {"id": 4, "start": 1.5, "end": 1.7, "text": "three"},
        ]
    )
    config = TranscriptionConfig(
        model="turbo",
        vad_filter=True,
        condition_on_previous_text=False,
        repetition_penalty=1.1,
        no_repeat_ngram_size=3,
    )
    transcriber = object.__new__(FasterWhisperTranscriber)
    transcriber.config = config
    transcriber._model = model

    result = transcriber.transcribe(str(audio_path), "tr")

    assert [segment["text"] for segment in result["segments"]] == [
        "one",
        "two",
        "three",
    ]
    assert model.received_options["condition_on_previous_text"] is False
    assert model.received_options["repetition_penalty"] == 1.1
    assert model.received_options["no_repeat_ngram_size"] == 3
