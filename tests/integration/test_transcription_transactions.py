from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tests.fakes import FakeAudioBackend, FakeTranscriber
from windows_audio_transcriber.application import (
    merge_session,
    record_session,
    transcribe_session,
)
from windows_audio_transcriber.config import RecordingConfig, TranscriptionConfig
from windows_audio_transcriber.errors import (
    GPUUnavailableError,
    ManifestError,
    ModelDownloadError,
    TranscriptionError,
)
from windows_audio_transcriber.session import ManifestStore, open_manifest


def _record(tmp_path: Path, microphone: bool = False) -> Path:
    return record_session(
        FakeAudioBackend(),
        RecordingConfig(
            output_root=tmp_path,
            system_device_id=10,
            system_language="en",
            microphone_enabled=microphone,
            microphone_device_id=20 if microphone else None,
            microphone_language="tr",
            duration_seconds=0.02,
            frames_per_buffer=64,
            minimum_free_bytes=0,
        ),
    )


def _raw_hashes(session: Path) -> dict[str, str]:
    manifest = open_manifest(session).read()
    values = {}
    for source, channel in manifest["channels"].items():
        if channel["enabled"]:
            path = Path(channel["wav_path"])
            values[source] = hashlib.sha256(path.read_bytes()).hexdigest()
    return values


def _assert_failed_run_is_retryable(session: Path, expected_stage: str) -> None:
    manifest = open_manifest(session).read()
    run = manifest["transcription_runs"][-1]
    assert manifest["status"] == "recorded"
    assert manifest["active_transcription_run_id"] is None
    assert run["status"] == "failed"
    assert run["error"]["retryable"] is True
    assert run["error"]["raw_assets_preserved"] is True
    assert expected_stage in run["error"]["stage"]
    run_file = Path(run["directory"]) / "run.json"
    assert json.loads(run_file.read_text(encoding="utf-8"))["status"] == "failed"


def test_model_acquisition_failure_is_transactional(monkeypatch, tmp_path: Path) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)

    def acquisition_failure(_config):
        raise ModelDownloadError("interrupted model snapshot download")

    monkeypatch.setattr(
        "windows_audio_transcriber.application.FasterWhisperTranscriber",
        acquisition_failure,
    )
    with pytest.raises(ModelDownloadError, match="interrupted"):
        transcribe_session(session, TranscriptionConfig(model="turbo"))

    _assert_failed_run_is_retryable(session, "model_acquisition_or_initialization")
    assert _raw_hashes(session) == before


def test_generator_consumption_failure_is_transactional(tmp_path: Path) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)

    class GeneratorFailure:
        def transcribe(self, _audio_path, _language):
            raise GPUUnavailableError("cublas64_12.dll failed during generator iteration")

    with pytest.raises(GPUUnavailableError, match="cublas64_12"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=GeneratorFailure(),
        )

    _assert_failed_run_is_retryable(session, "transcribing_system")
    assert _raw_hashes(session) == before


def test_microphone_failure_preserves_completed_system_result_and_retry_state(
    tmp_path: Path,
) -> None:
    session = _record(tmp_path, microphone=True)
    before = _raw_hashes(session)

    class MicrophoneFailureAfterSystemSuccess(FakeTranscriber):
        def transcribe(self, audio_path, language):
            if "microphone" in Path(audio_path).name:
                raise TranscriptionError("simulated microphone inference failure")
            return super().transcribe(audio_path, language)

    with pytest.raises(TranscriptionError, match="microphone inference failure"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=MicrophoneFailureAfterSystemSuccess(),
        )

    manifest = open_manifest(session).read()
    failed_run = manifest["transcription_runs"][-1]
    system_result = Path(failed_run["channels"]["system"]["segments_path"])
    assert manifest["status"] == "recorded"
    assert manifest["transcription"] is None
    assert manifest["active_transcription_run_id"] is None
    assert failed_run["status"] == "failed"
    assert failed_run["error"]["stage"] == "transcribing_microphone"
    assert failed_run["channels"]["system"]["status"] == "completed"
    assert system_result.exists()
    assert json.loads(system_result.read_text(encoding="utf-8"))["source"] == "system"
    assert _raw_hashes(session) == before


def test_segment_persistence_failure_is_transactional(monkeypatch, tmp_path: Path) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)

    def persistence_failure(_path, _result):
        raise TranscriptionError("simulated disk-full segment write")

    monkeypatch.setattr(
        "windows_audio_transcriber.application.write_segment_json", persistence_failure
    )
    with pytest.raises(TranscriptionError, match="disk-full"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=FakeTranscriber(),
        )

    _assert_failed_run_is_retryable(session, "writing_system_segments")
    assert _raw_hashes(session) == before


def test_manifest_persistence_failure_is_finalized_on_retryable_state(
    monkeypatch, tmp_path: Path
) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)
    original_write = ManifestStore.write
    failed_once = False

    def one_shot_failure(self, data):
        nonlocal failed_once
        if data.get("status") == "processing" and not failed_once:
            failed_once = True
            raise ManifestError("simulated atomic manifest replace failure")
        return original_write(self, data)

    monkeypatch.setattr(ManifestStore, "write", one_shot_failure)
    with pytest.raises(ManifestError, match="atomic manifest replace"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=FakeTranscriber(),
        )

    _assert_failed_run_is_retryable(session, "creating_run")
    assert _raw_hashes(session) == before


def test_unexpected_exception_is_wrapped_and_transactional(tmp_path: Path) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)

    class UnexpectedFailure:
        def transcribe(self, _audio_path, _language):
            raise ValueError("unexpected fake adapter bug")

    with pytest.raises(TranscriptionError, match="unexpected fake adapter bug"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=UnexpectedFailure(),
        )

    _assert_failed_run_is_retryable(session, "transcribing_system")
    assert _raw_hashes(session) == before


def test_failed_run_requires_explicit_retry_and_is_preserved(tmp_path: Path) -> None:
    session = _record(tmp_path, microphone=True)
    before = _raw_hashes(session)

    class FirstFailure:
        def transcribe(self, _audio_path, _language):
            raise GPUUnavailableError("missing CUDA runtime")

    with pytest.raises(GPUUnavailableError):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=FirstFailure(),
        )
    failed_manifest = open_manifest(session).read()
    failed_run = failed_manifest["transcription_runs"][-1]
    failed_run_file = Path(failed_run["directory"]) / "run.json"

    with pytest.raises(ManifestError, match="--retry"):
        transcribe_session(
            session,
            TranscriptionConfig(model="turbo"),
            transcriber=FakeTranscriber(),
        )

    successful_dir = transcribe_session(
        session,
        TranscriptionConfig(model="turbo"),
        transcriber=FakeTranscriber(),
        retry=True,
    )
    final = open_manifest(session).read()
    assert final["status"] == "completed"
    assert final["transcription"]["run_id"] != failed_run["run_id"]
    assert failed_run_file.exists()
    assert json.loads(failed_run_file.read_text(encoding="utf-8"))["status"] == "failed"
    assert (successful_dir / "run.json").exists()
    merge_session(session)
    assert _raw_hashes(session) == before


def test_retry_recovers_legacy_stale_processing_and_orphan_directory(
    tmp_path: Path,
) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)
    store = open_manifest(session)
    stale_id = "a4018cec-2bad-49d6-947a-39226718d416"
    stale_dir = session / "transcription" / stale_id
    stale_dir.mkdir()
    legacy = store.read()
    legacy["status"] = "processing"
    legacy.pop("transcription_runs", None)
    legacy.pop("active_transcription_run_id", None)
    store.write(legacy)

    new_dir = transcribe_session(
        session,
        TranscriptionConfig(model="turbo"),
        transcriber=FakeTranscriber(),
        retry=True,
    )

    recovered = store.read()
    stale_runs = [run for run in recovered["transcription_runs"] if run["run_id"] == stale_id]
    assert stale_runs[0]["status"] == "failed"
    assert stale_runs[0]["stage"] == "stale_processing_recovered"
    assert json.loads((stale_dir / "run.json").read_text(encoding="utf-8"))["status"] == "failed"
    assert recovered["status"] == "completed"
    assert recovered["transcription"]["run_id"] == new_dir.name
    assert _raw_hashes(session) == before


def test_failed_reprocessing_keeps_prior_success_mergeable(tmp_path: Path) -> None:
    session = _record(tmp_path)
    before = _raw_hashes(session)
    transcribe_session(
        session,
        TranscriptionConfig(model="turbo"),
        transcriber=FakeTranscriber(),
    )
    successful = open_manifest(session).read()["transcription"]
    successful_path = Path(successful["channels"]["system"]["segments_path"])
    successful_hash = hashlib.sha256(successful_path.read_bytes()).hexdigest()

    class ReprocessingFailure:
        def transcribe(self, _audio_path, _language):
            raise GPUUnavailableError("later GPU failure")

    with pytest.raises(GPUUnavailableError):
        transcribe_session(
            session,
            TranscriptionConfig(model="large-v3"),
            transcriber=ReprocessingFailure(),
        )

    after = open_manifest(session).read()
    assert after["status"] == "completed"
    assert after["transcription"]["run_id"] == successful["run_id"]
    assert hashlib.sha256(successful_path.read_bytes()).hexdigest() == successful_hash
    merge_session(session)
    assert _raw_hashes(session) == before


def test_reprocessing_merge_outputs_are_run_scoped_and_prior_output_is_preserved(
    tmp_path: Path,
) -> None:
    session = _record(tmp_path, microphone=True)
    first_run = transcribe_session(
        session,
        TranscriptionConfig(model="turbo"),
        transcriber=FakeTranscriber(),
    )
    first_json, first_txt = merge_session(session)
    first_record = json.loads((first_run / "run.json").read_text(encoding="utf-8"))

    second_run = transcribe_session(
        session,
        TranscriptionConfig(model="large-v3"),
        transcriber=FakeTranscriber(),
    )
    second_json, second_txt = merge_session(session)

    assert first_json.parent == first_run
    assert first_txt.parent == first_run
    assert second_json.parent == second_run
    assert second_txt.parent == second_run
    assert second_txt != first_txt
    assert first_json.exists()
    assert first_txt.exists()
    assert second_json.exists()
    assert second_txt.exists()
    assert first_record["schema_version"] == 2
    assert first_record["settings"]["vad_filter"] is True
    assert first_record["settings"]["vad_min_speech_duration_ms"] == 250
    assert first_record["settings"]["condition_on_previous_text"] is False
