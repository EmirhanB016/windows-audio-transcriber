from pathlib import Path

import pytest

from windows_audio_transcriber.config import RecordingConfig, TranscriptionConfig
from windows_audio_transcriber.errors import ConfigurationError


def test_separate_channel_languages_round_trip_to_manifest() -> None:
    config = RecordingConfig(
        output_root=Path("session-data"),
        system_device_id=4,
        system_language="en",
        microphone_enabled=True,
        microphone_device_id=7,
        microphone_language="tr",
        duration_seconds=600,
    )

    serialized = config.to_manifest_dict()

    assert serialized["system_language"] == "en"
    assert serialized["microphone_language"] == "tr"
    assert serialized["microphone_enabled"] is True


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"system_language": "de"}, "System language"),
        ({"microphone_enabled": True}, "no microphone device"),
        ({"duration_seconds": 0}, "greater than zero"),
    ],
)
def test_invalid_recording_configuration_is_actionable(kwargs: dict, message: str) -> None:
    values = {
        "output_root": Path("session-data"),
        "system_device_id": 1,
        "system_language": "en",
    }
    values.update(kwargs)
    with pytest.raises(ConfigurationError, match=message):
        RecordingConfig(**values)


@pytest.mark.parametrize("model", ["large-v3", "turbo"])
def test_required_models_are_supported(model: str) -> None:
    assert TranscriptionConfig(model=model).model == model


def test_invalid_model_is_rejected() -> None:
    with pytest.raises(ConfigurationError, match="large-v3.*turbo"):
        TranscriptionConfig(model="small")


def test_transcription_quality_defaults_are_versioned_and_vad_safe() -> None:
    settings = TranscriptionConfig(model="turbo").to_dict()

    assert settings["vad_filter"] is True
    assert settings["vad_threshold"] == 0.5
    assert settings["vad_neg_threshold"] == 0.35
    assert settings["vad_min_speech_duration_ms"] == 250
    assert settings["vad_min_silence_duration_ms"] == 500
    assert settings["condition_on_previous_text"] is False
    assert settings["no_speech_threshold"] == 0.6
    assert settings["log_prob_threshold"] == -1.0
    assert settings["repetition_penalty"] == 1.0
    assert settings["no_repeat_ngram_size"] == 0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"vad_threshold": 1.1}, "VAD threshold"),
        ({"vad_min_silence_duration_ms": -1}, "minimum silence"),
        ({"repetition_penalty": 0}, "Repetition penalty"),
        ({"no_repeat_ngram_size": -1}, "n-gram"),
    ],
)
def test_invalid_transcription_quality_settings_are_actionable(
    kwargs: dict, message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message):
        TranscriptionConfig(model="turbo", **kwargs)
