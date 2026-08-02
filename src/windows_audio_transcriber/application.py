from __future__ import annotations

import platform
import uuid
from pathlib import Path
from typing import Any

from windows_audio_transcriber.audio.base import AudioBackend, AudioDevice, Source
from windows_audio_transcriber.audio.capture import (
    CaptureCoordinator,
    CaptureStats,
    ensure_disk_space,
    required_disk_bytes,
)
from windows_audio_transcriber.audio.wav_validation import validate_pcm_wav
from windows_audio_transcriber.config import RecordingConfig, TranscriptionConfig
from windows_audio_transcriber.errors import (
    AudioDeviceError,
    ManifestError,
    PrototypeError,
    TranscriptionCancelled,
    TranscriptionError,
)
from windows_audio_transcriber.session import (
    ManifestStore,
    open_manifest,
    utc_now,
    write_json_atomic,
)
from windows_audio_transcriber.transcription.base import Transcriber
from windows_audio_transcriber.transcription.faster_whisper_adapter import (
    FasterWhisperTranscriber,
    write_segment_json,
)
from windows_audio_transcriber.transcription.merge import (
    load_segment_result,
    merge_segments,
    write_merge_outputs,
)

TRANSCRIPTION_RUN_SCHEMA_VERSION = 2


def find_device(devices: list[AudioDevice], device_id: int, source: Source) -> AudioDevice:
    for device in devices:
        if device.id == device_id and device.source == source:
            return device
    available = ", ".join(str(item.id) for item in devices if item.source == source) or "none"
    raise AudioDeviceError(
        f"Selected {source} device {device_id} was not found. Available IDs: {available}. "
        "Run 'wat-m0 devices' to refresh the inventory."
    )


def record_session(backend: AudioBackend, config: RecordingConfig) -> Path:
    config.output_root.mkdir(parents=True, exist_ok=True)
    devices = backend.enumerate_devices()
    system = find_device(devices, config.system_device_id, "system")
    selected = [system]
    microphone = None
    if config.microphone_enabled:
        assert config.microphone_device_id is not None
        microphone = find_device(devices, config.microphone_device_id, "microphone")
        selected.append(microphone)
    ensure_disk_space(
        config.output_root,
        required_disk_bytes(selected, config.duration_seconds, config.minimum_free_bytes),
    )
    store = ManifestStore.create(config.output_root, config)
    store.transition("recording")
    data = store.read()
    channel_paths: list[tuple[AudioDevice, Path]] = [
        (system, Path(data["channels"]["system"]["wav_path"]))
    ]
    if microphone is not None:
        channel_paths.append(
            (microphone, Path(data["channels"]["microphone"]["wav_path"]))
        )

    def checkpoint(stats: dict[Source, CaptureStats]) -> None:
        manifest = store.read()
        for source, value in stats.items():
            manifest["channels"][source]["capture"] = value.to_dict()
        store.write(manifest)

    coordinator = CaptureCoordinator(backend, config.frames_per_buffer)
    try:
        stats = coordinator.record(
            channel_paths,
            config.duration_seconds,
            checkpoint=checkpoint,
        )
        manifest = store.read()
        for source, value in stats.items():
            manifest["channels"][source]["capture"] = value.to_dict()
        store.write(manifest)
        store.transition("recorded")
    except Exception as exc:
        try:
            store.transition(
                "failed",
                error={
                    "at": utc_now(),
                    "subsystem": "capture",
                    "message": str(exc),
                    "raw_assets_preserved": True,
                },
            )
        except ManifestError:
            pass
        raise
    return store.path.parent


def validate_session_wavs(session: Path) -> dict[str, dict[str, object]]:
    store = open_manifest(session)
    data = store.read()
    results: dict[str, dict[str, object]] = {}
    identities: set[Path] = set()
    for source in ("system", "microphone"):
        channel = data["channels"][source]
        if not channel["enabled"]:
            continue
        path = Path(channel["wav_path"]).resolve()
        if path in identities:
            raise ManifestError("System and microphone unexpectedly reference the same WAV file.")
        identities.add(path)
        results[source] = validate_pcm_wav(path).to_dict()
    return results


def transcribe_session(
    session: Path,
    config: TranscriptionConfig,
    transcriber: Transcriber | None = None,
    retry: bool = False,
) -> Path:
    store = open_manifest(session)
    manifest = store.read()
    runs = manifest.get("transcription_runs", [])
    last_run_failed = bool(runs and runs[-1].get("status") in {"failed", "cancelled"})
    if manifest["status"] in ("processing", "failed") and not retry:
        raise ManifestError(
            f"Session transcription is '{manifest['status']}'. Verify no transcription "
            "process remains, then rerun with '--retry' to preserve and recover the prior run."
        )
    if manifest["status"] in ("recorded", "completed") and last_run_failed and not retry:
        raise ManifestError(
            "The previous transcription run failed or was cancelled. Rerun with '--retry'; "
            "the failed run and raw WAV files will be preserved."
        )
    if manifest["status"] not in ("recorded", "completed", "processing", "failed"):
        raise ManifestError(
            "Transcription is allowed only after recording has stopped and finalized; "
            f"session status is '{manifest['status']}'."
        )
    validate_session_wavs(session)
    if retry:
        _recover_transcription_for_retry(store)
    manifest = store.read()
    if manifest["status"] not in ("recorded", "completed"):
        raise ManifestError(
            f"Session status '{manifest['status']}' is not recoverable for transcription."
        )

    run_id = str(uuid.uuid4())
    run_dir = store.path.parent / "transcription" / run_id
    run = {
        "schema_version": TRANSCRIPTION_RUN_SCHEMA_VERSION,
        "run_id": run_id,
        "status": "preparing",
        "stage": "creating_run",
        "settings": config.to_dict(),
        "directory": str(run_dir.resolve()),
        "started_at": utc_now(),
        "updated_at": utc_now(),
        "finished_at": None,
        "channels": {},
        "error": None,
    }
    stage = "creating_run"
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
        _write_run_record(run_dir, run)
        manifest = store.read()
        manifest.setdefault("transcription_runs", []).append(run.copy())
        manifest["active_transcription_run_id"] = run_id
        manifest["status"] = "processing"
        store.write(manifest)

        stage = "model_acquisition_or_initialization"
        _checkpoint_run(store, run_dir, run, stage)
        engine = transcriber or FasterWhisperTranscriber(config)
        for source in ("system", "microphone"):
            current = store.read()
            channel = current["channels"][source]
            if not channel["enabled"]:
                continue
            stage = f"transcribing_{source}"
            _checkpoint_run(store, run_dir, run, stage)
            result = engine.transcribe(channel["wav_path"], channel["language"])
            result.update(
                {
                    "source": source,
                    "source_label": "Sistem" if source == "system" else "Ben",
                    "session_id": current["session_id"],
                    "run_id": run_id,
                }
            )
            path = run_dir / f"{source}_segments.json"
            stage = f"writing_{source}_segments"
            _checkpoint_run(store, run_dir, run, stage)
            write_segment_json(path, result)
            run["channels"][source] = {
                "status": "completed",
                "segments_path": str(path.resolve()),
                "language": channel["language"],
            }
            _checkpoint_run(store, run_dir, run, f"{source}_completed")

        stage = "committing_completed_run"
        run["status"] = "completed"
        run["stage"] = "completed"
        run["finished_at"] = utc_now()
        run["updated_at"] = utc_now()
        _write_run_record(run_dir, run)
        current = store.read()
        _upsert_run(current, run)
        current["transcription"] = {
            "run_id": run_id,
            "settings": config.to_dict(),
            "finished_at": utc_now(),
            "channels": run["channels"],
        }
        for source, channel_result in run["channels"].items():
            current["channels"][source]["segments_path"] = channel_result["segments_path"]
        current["active_transcription_run_id"] = None
        current["status"] = "completed"
        store.write(current)
    except BaseException as exc:
        cancelled = isinstance(exc, KeyboardInterrupt)
        failure = _finalize_transcription_failure(
            store=store,
            run_dir=run_dir,
            run=run,
            stage=stage,
            exc=exc,
            cancelled=cancelled,
        )
        if cancelled:
            raise TranscriptionCancelled(failure) from exc
        if isinstance(exc, PrototypeError):
            raise
        raise TranscriptionError(failure) from exc
    return run_dir


def _write_run_record(run_dir: Path, run: dict[str, Any]) -> None:
    write_json_atomic(run_dir / "run.json", run, "transcription run record")


def _upsert_run(manifest: dict[str, Any], run: dict[str, Any]) -> None:
    runs = manifest.setdefault("transcription_runs", [])
    for index, existing in enumerate(runs):
        if existing.get("run_id") == run["run_id"]:
            runs[index] = run.copy()
            return
    runs.append(run.copy())


def _checkpoint_run(
    store: ManifestStore, run_dir: Path, run: dict[str, Any], stage: str
) -> None:
    run["status"] = "processing"
    run["stage"] = stage
    run["updated_at"] = utc_now()
    _write_run_record(run_dir, run)
    manifest = store.read()
    _upsert_run(manifest, run)
    store.write(manifest)


def _finalize_transcription_failure(
    store: ManifestStore,
    run_dir: Path,
    run: dict[str, Any],
    stage: str,
    exc: BaseException,
    cancelled: bool,
) -> str:
    if cancelled:
        message = "Transcription was cancelled or interrupted by the user."
        status = "cancelled"
    else:
        detail = str(exc).strip() or type(exc).__name__
        message = f"Transcription failed during '{stage}': {detail}"
        status = "failed"
    error = {
        "at": utc_now(),
        "subsystem": "transcription",
        "run_id": run["run_id"],
        "stage": stage,
        "exception_type": type(exc).__name__,
        "message": message,
        "raw_assets_preserved": True,
        "retryable": True,
    }
    run["status"] = status
    run["stage"] = status
    run["error"] = error
    run["finished_at"] = utc_now()
    run["updated_at"] = utc_now()
    persistence_errors: list[str] = []
    try:
        if run_dir.exists():
            _write_run_record(run_dir, run)
    except ManifestError as persist_exc:
        persistence_errors.append(str(persist_exc))
    try:
        manifest = store.read()
        _upsert_run(manifest, run)
        manifest.setdefault("errors", []).append(error)
        manifest["active_transcription_run_id"] = None
        manifest["status"] = "completed" if manifest.get("transcription") else "recorded"
        store.write(manifest)
    except ManifestError as persist_exc:
        persistence_errors.append(str(persist_exc))
    if persistence_errors:
        message += " Failure-state persistence also reported: " + "; ".join(
            persistence_errors
        )
    return message


def _recover_transcription_for_retry(store: ManifestStore) -> None:
    manifest = store.read()
    status = manifest["status"]
    runs = manifest.setdefault("transcription_runs", [])
    known_ids = {str(run.get("run_id")) for run in runs}
    transcription_root = store.path.parent / "transcription"
    recovered_at = utc_now()

    if status == "failed":
        transcription_failure = any(
            error.get("subsystem") == "transcription"
            for error in manifest.get("errors", [])
        ) or bool(runs)
        if not transcription_failure:
            raise ManifestError(
                "This session failed during capture, not transcription; --retry cannot "
                "reinterpret it as a finalized recording."
            )

    if status == "processing":
        for run in runs:
            if run.get("status") in {"preparing", "processing"}:
                recovery_error = {
                    "at": recovered_at,
                    "subsystem": "transcription",
                    "run_id": run.get("run_id"),
                    "stage": run.get("stage", "unknown"),
                    "exception_type": "StaleProcessingRun",
                    "message": "A prior processing run had no live process and was recovered for retry.",
                    "raw_assets_preserved": True,
                    "retryable": True,
                }
                run.update(
                    {
                        "status": "failed",
                        "stage": "stale_processing_recovered",
                        "finished_at": recovered_at,
                        "updated_at": recovered_at,
                        "error": recovery_error,
                    }
                )
                run_dir = Path(run.get("directory", ""))
                if run_dir.is_dir():
                    _write_run_record(run_dir, run)
                manifest.setdefault("errors", []).append(recovery_error)

        if transcription_root.is_dir():
            for run_dir in transcription_root.iterdir():
                if not run_dir.is_dir() or run_dir.name in known_ids:
                    continue
                recovery_error = {
                    "at": recovered_at,
                    "subsystem": "transcription",
                    "run_id": run_dir.name,
                    "stage": "unknown_legacy_stage",
                    "exception_type": "StaleProcessingRun",
                    "message": "An orphaned legacy transcription directory was preserved and marked failed for retry.",
                    "raw_assets_preserved": True,
                    "retryable": True,
                }
                orphan = {
                    "schema_version": 1,
                    "run_id": run_dir.name,
                    "status": "failed",
                    "stage": "stale_processing_recovered",
                    "settings": None,
                    "directory": str(run_dir.resolve()),
                    "started_at": None,
                    "updated_at": recovered_at,
                    "finished_at": recovered_at,
                    "channels": {},
                    "error": recovery_error,
                }
                _write_run_record(run_dir, orphan)
                runs.append(orphan)
                manifest.setdefault("errors", []).append(recovery_error)

    manifest["active_transcription_run_id"] = None
    manifest["status"] = "completed" if manifest.get("transcription") else "recorded"
    store.write(manifest)


def merge_session(session: Path) -> tuple[Path, Path]:
    store = open_manifest(session)
    manifest = store.read()
    if manifest["status"] != "completed":
        raise ManifestError("Merge requires a completed post-recording transcription run.")
    results: dict[Source, dict[str, Any]] = {}
    starts: dict[Source, int] = {}
    successful_channels = (manifest.get("transcription") or {}).get("channels", {})
    for source in ("system", "microphone"):
        channel = manifest["channels"][source]
        if not channel["enabled"]:
            continue
        capture = channel.get("capture") or {}
        start = capture.get("started_monotonic_ns")
        path = (successful_channels.get(source) or {}).get("segments_path") or channel.get(
            "segments_path"
        )
        if start is None or path is None:
            raise ManifestError(f"Channel '{source}' lacks capture timing or raw segments.")
        starts[source] = int(start)
        results[source] = load_segment_result(Path(path))
    merged = merge_segments(results, starts)
    run_id = manifest["transcription"]["run_id"]
    run_dir = Path(next(iter(successful_channels.values()))["segments_path"]).parent
    merged_json = run_dir / "merged_raw.json"
    transcript_txt = run_dir / "transcript.txt"
    dual_channel = bool(manifest["channels"]["microphone"]["enabled"])
    write_merge_outputs(merged_json, transcript_txt, merged, dual_channel)
    outputs = {
        "merged_raw_json": str(merged_json.resolve()),
        "transcript_txt": str(transcript_txt.resolve()),
    }
    manifest["outputs"] = outputs
    manifest["transcription"]["outputs"] = outputs
    for run in manifest.get("transcription_runs", []):
        if run.get("run_id") == run_id:
            run["outputs"] = outputs
            _write_run_record(run_dir, run)
            break
    store.write(manifest)
    return merged_json, transcript_txt


def runtime_snapshot() -> dict[str, str]:
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "machine": platform.machine(),
    }
