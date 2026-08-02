import json
from pathlib import Path

import pytest

from windows_audio_transcriber.config import RecordingConfig
from windows_audio_transcriber.errors import ManifestError
from windows_audio_transcriber.session import ManifestStore


def config(tmp_path: Path) -> RecordingConfig:
    return RecordingConfig(
        output_root=tmp_path,
        system_device_id=1,
        system_language="tr",
        microphone_enabled=True,
        microphone_device_id=2,
        microphone_language="tr",
    )


def test_manifest_is_immediately_recoverable_and_paths_are_separate(tmp_path: Path) -> None:
    store = ManifestStore.create(tmp_path, config(tmp_path))
    store.transition("recording")

    recovered = ManifestStore(store.path).read()

    assert recovered["status"] == "recording"
    assert recovered["channels"]["system"]["wav_path"] != recovered["channels"]["microphone"]["wav_path"]
    assert not list(store.path.parent.glob("*.tmp"))
    json.loads(store.path.read_text(encoding="utf-8"))


def test_valid_m0_session_lifecycle(tmp_path: Path) -> None:
    store = ManifestStore.create(tmp_path, config(tmp_path))
    for state in ("recording", "recorded", "processing", "completed"):
        store.transition(state)
    assert store.read()["status"] == "completed"


def test_invalid_transition_is_rejected_without_mutation(tmp_path: Path) -> None:
    store = ManifestStore.create(tmp_path, config(tmp_path))
    with pytest.raises(ManifestError, match="preparing -> completed"):
        store.transition("completed")
    assert store.read()["status"] == "preparing"


def test_microphone_disabled_has_no_file_path(tmp_path: Path) -> None:
    disabled = RecordingConfig(
        output_root=tmp_path,
        system_device_id=1,
        system_language="en",
    )
    store = ManifestStore.create(tmp_path, disabled)
    channel = store.read()["channels"]["microphone"]
    assert channel == {
        "enabled": False,
        "language": "tr",
        "device_id": None,
        "wav_path": None,
        "capture": None,
        "segments_path": None,
    }

