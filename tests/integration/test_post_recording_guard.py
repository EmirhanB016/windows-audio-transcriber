import hashlib
from pathlib import Path

import pytest

from tests.fakes import FakeAudioBackend, FakeTranscriber
from windows_audio_transcriber.application import record_session, transcribe_session
from windows_audio_transcriber.config import RecordingConfig, TranscriptionConfig
from windows_audio_transcriber.errors import (
    GPUUnavailableError,
    ManifestError,
    TranscriptionCancelled,
)
from windows_audio_transcriber.session import ManifestStore, open_manifest


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_transcription_cannot_start_during_recording(tmp_path: Path) -> None:
    recording = RecordingConfig(
        output_root=tmp_path,
        system_device_id=10,
        system_language="en",
    )
    store = ManifestStore.create(tmp_path, recording)
    store.transition("recording")

    with pytest.raises(ManifestError, match="only after recording has stopped"):
        transcribe_session(
            store.path.parent,
            TranscriptionConfig(model="turbo", device="cpu", compute_type="int8"),
            transcriber=FakeTranscriber(),
        )

    assert store.read()["status"] == "recording"


def test_gpu_initialization_failure_is_recorded_and_raw_audio_survives(
    monkeypatch, tmp_path: Path
) -> None:
    session = record_session(
        FakeAudioBackend(),
        RecordingConfig(
            output_root=tmp_path,
            system_device_id=10,
            system_language="en",
            duration_seconds=0.02,
            frames_per_buffer=64,
            minimum_free_bytes=0,
        ),
    )
    initial = open_manifest(session).read()
    raw_path = Path(initial["channels"]["system"]["wav_path"])
    raw_hash = _sha256(raw_path)

    def fail_to_load(_config):
        raise GPUUnavailableError("cudnn64_9.dll is missing")

    monkeypatch.setattr(
        "windows_audio_transcriber.application.FasterWhisperTranscriber", fail_to_load
    )

    with pytest.raises(GPUUnavailableError, match="cudnn64_9"):
        transcribe_session(session, TranscriptionConfig(model="large-v3"))

    manifest = open_manifest(session).read()
    assert manifest["status"] == "recorded"
    assert manifest["transcription_runs"][-1]["status"] == "failed"
    assert manifest["active_transcription_run_id"] is None
    assert manifest["errors"][-1]["raw_assets_preserved"] is True
    assert raw_path.exists()
    assert _sha256(raw_path) == raw_hash


def test_interruption_cannot_leave_session_stuck_processing(tmp_path: Path) -> None:
    session = record_session(
        FakeAudioBackend(),
        RecordingConfig(
            output_root=tmp_path,
            system_device_id=10,
            system_language="en",
            duration_seconds=0.02,
            frames_per_buffer=64,
            minimum_free_bytes=0,
        ),
    )
    before = open_manifest(session).read()
    raw_path = Path(before["channels"]["system"]["wav_path"])
    raw_hash = _sha256(raw_path)

    class InterruptedTranscriber:
        def transcribe(self, _audio_path, _language):
            raise KeyboardInterrupt

    with pytest.raises(TranscriptionCancelled, match="cancelled or interrupted"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=InterruptedTranscriber(),
        )

    recovered = open_manifest(session).read()
    assert recovered["status"] == "recorded"
    assert recovered["transcription_runs"][-1]["status"] == "cancelled"
    assert _sha256(raw_path) == raw_hash
