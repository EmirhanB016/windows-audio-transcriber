import json
import wave
from pathlib import Path

from tests.fakes import FakeAudioBackend, FakeTranscriber
from windows_audio_transcriber.application import (
    merge_session,
    record_session,
    transcribe_session,
    validate_session_wavs,
)
from windows_audio_transcriber.config import RecordingConfig, TranscriptionConfig
from windows_audio_transcriber.session import open_manifest


def test_synthetic_dual_channel_record_transcribe_merge(tmp_path: Path) -> None:
    backend = FakeAudioBackend()
    recording = RecordingConfig(
        output_root=tmp_path,
        system_device_id=10,
        system_language="en",
        microphone_enabled=True,
        microphone_device_id=20,
        microphone_language="tr",
        duration_seconds=0.04,
        frames_per_buffer=64,
        minimum_free_bytes=0,
    )

    session = record_session(backend, recording)
    validation = validate_session_wavs(session)
    run_dir = transcribe_session(
        session,
        TranscriptionConfig(model="turbo", device="cpu", compute_type="int8"),
        transcriber=FakeTranscriber(),
    )
    merged_json, transcript_txt = merge_session(session)

    manifest = open_manifest(session).read()
    assert manifest["status"] == "completed"
    assert validation["system"]["compression"] == "NONE"
    assert validation["microphone"]["compression"] == "NONE"
    assert Path(manifest["channels"]["system"]["wav_path"]) != Path(
        manifest["channels"]["microphone"]["wav_path"]
    )
    with wave.open(manifest["channels"]["system"]["wav_path"], "rb") as system_wav:
        system_sample = system_wav.readframes(1)
    with wave.open(manifest["channels"]["microphone"]["wav_path"], "rb") as mic_wav:
        microphone_sample = mic_wav.readframes(1)
    assert system_sample != microphone_sample
    assert (run_dir / "system_segments.json").exists()
    assert (run_dir / "microphone_segments.json").exists()
    raw = json.loads(merged_json.read_text(encoding="utf-8"))
    text = transcript_txt.read_text(encoding="utf-8")
    assert raw["timestamps_are_internal_only"] is True
    assert {item["source_label"] for item in raw["segments"]} == {"Sistem", "Ben"}
    assert "Sistem" in text and "Ben" in text
    assert "session_start_ns" not in text
    assert all(stream.closed for stream in backend.streams)

