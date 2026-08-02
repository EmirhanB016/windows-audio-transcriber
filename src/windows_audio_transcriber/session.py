from __future__ import annotations

import json
import os
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from windows_audio_transcriber.config import RecordingConfig
from windows_audio_transcriber.errors import ManifestError

SCHEMA_VERSION = 1
SESSION_STATES = (
    "preparing",
    "recording",
    "recorded",
    "processing",
    "completed",
    "interrupted",
    "failed",
)
ALLOWED_TRANSITIONS = {
    "preparing": {"recording", "interrupted", "failed"},
    "recording": {"recorded", "interrupted", "failed"},
    "recorded": {"processing", "failed"},
    "processing": {"recorded", "completed", "interrupted", "failed"},
    "completed": {"processing"},
    "interrupted": set(),
    "failed": set(),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ManifestStore:
    """Atomic JSON manifest store and M0 recovery authority."""

    def __init__(self, path: Path):
        self.path = path

    @classmethod
    def create(cls, output_root: Path, config: RecordingConfig) -> "ManifestStore":
        session_id = str(uuid.uuid4())
        session_dir = output_root.resolve() / session_id
        capture_dir = session_dir / "capture"
        transcription_dir = session_dir / "transcription"
        transcript_dir = session_dir / "transcript"
        capture_dir.mkdir(parents=True, exist_ok=False)
        transcription_dir.mkdir()
        transcript_dir.mkdir()
        store = cls(session_dir / "session.json")
        channels: dict[str, Any] = {
            "system": {
                "enabled": True,
                "language": config.system_language,
                "device_id": config.system_device_id,
                "wav_path": str((capture_dir / "system_raw.wav").resolve()),
                "capture": None,
                "segments_path": None,
            },
            "microphone": {
                "enabled": config.microphone_enabled,
                "language": config.microphone_language,
                "device_id": config.microphone_device_id,
                "wav_path": (
                    str((capture_dir / "microphone_raw.wav").resolve())
                    if config.microphone_enabled
                    else None
                ),
                "capture": None,
                "segments_path": None,
            },
        }
        store.write(
            {
                "schema_version": SCHEMA_VERSION,
                "session_id": session_id,
                "status": "preparing",
                "created_at": utc_now(),
                "updated_at": utc_now(),
                "recording_settings": config.to_manifest_dict(),
                "channels": channels,
                "transcription": None,
                "transcription_runs": [],
                "active_transcription_run_id": None,
                "outputs": {},
                "errors": [],
            }
        )
        return store

    def read(self) -> dict[str, Any]:
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ManifestError(f"Cannot read session manifest '{self.path}': {exc}") from exc
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ManifestError(
                f"Unsupported session manifest schema: {data.get('schema_version')!r}."
            )
        if data.get("status") not in SESSION_STATES:
            raise ManifestError(f"Invalid session status: {data.get('status')!r}.")
        return data

    def write(self, data: dict[str, Any]) -> None:
        data = deepcopy(data)
        data["updated_at"] = utc_now()
        write_json_atomic(self.path, data, "session manifest")

    def update(self, **changes: Any) -> dict[str, Any]:
        data = self.read()
        data.update(changes)
        self.write(data)
        return data

    def transition(self, target: str, error: dict[str, Any] | None = None) -> dict[str, Any]:
        data = self.read()
        current = data["status"]
        if target not in ALLOWED_TRANSITIONS[current]:
            raise ManifestError(f"Invalid session transition: {current} -> {target}.")
        data["status"] = target
        if error is not None:
            data["errors"].append(error)
        self.write(data)
        return data

    def update_channel(self, source: str, **changes: Any) -> dict[str, Any]:
        if source not in ("system", "microphone"):
            raise ManifestError(f"Unknown channel: {source!r}.")
        data = self.read()
        data["channels"][source].update(changes)
        self.write(data)
        return data


def open_manifest(session: Path) -> ManifestStore:
    path = session if session.name == "session.json" else session / "session.json"
    return ManifestStore(path.resolve())


def write_json_atomic(path: Path, data: dict[str, Any], description: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise ManifestError(f"Cannot persist {description} '{path}': {exc}") from exc
