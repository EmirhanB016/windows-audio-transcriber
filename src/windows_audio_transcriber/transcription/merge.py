from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from windows_audio_transcriber.errors import TranscriptionError

Source = Literal["system", "microphone"]
SOURCE_PRIORITY = {"system": 0, "microphone": 1}
SOURCE_LABEL = {"system": "Sistem", "microphone": "Ben"}


@dataclass(frozen=True, slots=True)
class MergedSegment:
    source: Source
    source_label: str
    source_segment_index: int
    channel_start_seconds: float
    channel_end_seconds: float
    session_start_ns: int
    session_end_ns: int
    text: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_segment_result(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            result = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise TranscriptionError(f"Cannot read raw segment JSON '{path}': {exc}") from exc
    if not isinstance(result.get("segments"), list):
        raise TranscriptionError(f"Raw segment JSON '{path}' has no segment list.")
    return result


def merge_segments(
    channel_results: dict[Source, dict[str, Any]],
    capture_start_ns: dict[Source, int],
) -> list[MergedSegment]:
    merged: list[MergedSegment] = []
    for source, result in channel_results.items():
        if source not in SOURCE_PRIORITY:
            raise TranscriptionError(f"Unknown transcript source: {source!r}.")
        if source not in capture_start_ns:
            raise TranscriptionError(f"Missing capture start reference for {source}.")
        origin = capture_start_ns[source]
        for fallback_index, segment in enumerate(result.get("segments", [])):
            try:
                start = float(segment["start"])
                end = float(segment["end"])
                text = str(segment["text"]).strip()
                index = int(segment.get("id", fallback_index))
            except (KeyError, TypeError, ValueError) as exc:
                raise TranscriptionError(
                    f"Invalid {source} segment at index {fallback_index}: {exc}"
                ) from exc
            if start < 0 or end < start:
                raise TranscriptionError(
                    f"Invalid {source} segment time range at index {fallback_index}."
                )
            if not text:
                continue
            merged.append(
                MergedSegment(
                    source=source,
                    source_label=SOURCE_LABEL[source],
                    source_segment_index=index,
                    channel_start_seconds=start,
                    channel_end_seconds=end,
                    session_start_ns=origin + round(start * 1_000_000_000),
                    session_end_ns=origin + round(end * 1_000_000_000),
                    text=text,
                )
            )
    return sorted(
        merged,
        key=lambda item: (
            item.session_start_ns,
            item.session_end_ns,
            SOURCE_PRIORITY[item.source],
            item.source_segment_index,
        ),
    )


def render_txt(segments: list[MergedSegment], dual_channel: bool) -> str:
    if not segments:
        return ""
    if not dual_channel:
        return "\n\n".join(segment.text for segment in segments) + "\n"
    blocks: list[tuple[str, list[str]]] = []
    for segment in segments:
        if blocks and blocks[-1][0] == segment.source_label:
            blocks[-1][1].append(segment.text)
        else:
            blocks.append((segment.source_label, [segment.text]))
    rendered = [f"{label}\n{' '.join(texts)}" for label, texts in blocks]
    return "\n\n".join(rendered) + "\n"


def write_merge_outputs(
    merged_json_path: Path,
    transcript_path: Path,
    segments: list[MergedSegment],
    dual_channel: bool,
) -> None:
    merged_json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "timestamps_are_internal_only": True,
        "segments": [segment.to_dict() for segment in segments],
    }
    json_temp = merged_json_path.with_suffix(merged_json_path.suffix + ".tmp")
    txt_temp = transcript_path.with_suffix(transcript_path.suffix + ".tmp")
    try:
        with json_temp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with txt_temp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(render_txt(segments, dual_channel))
        json_temp.replace(merged_json_path)
        txt_temp.replace(transcript_path)
    except OSError as exc:
        json_temp.unlink(missing_ok=True)
        txt_temp.unlink(missing_ok=True)
        raise TranscriptionError(f"Cannot write merged transcript output: {exc}") from exc
