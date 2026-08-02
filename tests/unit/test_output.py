import json
from pathlib import Path

from windows_audio_transcriber.transcription.merge import (
    MergedSegment,
    write_merge_outputs,
)


def test_output_preserves_internal_timestamps_only_in_json(tmp_path: Path) -> None:
    segment = MergedSegment(
        source="microphone",
        source_label="Ben",
        source_segment_index=0,
        channel_start_seconds=1.25,
        channel_end_seconds=2.0,
        session_start_ns=1_250_000_000,
        session_end_ns=2_000_000_000,
        text="Türkçe: ç, ğ, ı, İ, ö, ş, ü.",
    )
    json_path = tmp_path / "merged_raw.json"
    txt_path = tmp_path / "transcript.txt"

    write_merge_outputs(json_path, txt_path, [segment], dual_channel=True)

    raw = json.loads(json_path.read_text(encoding="utf-8"))
    text = txt_path.read_text(encoding="utf-8")
    assert raw["segments"][0]["session_start_ns"] == 1_250_000_000
    assert text == "Ben\nTürkçe: ç, ğ, ı, İ, ö, ş, ü.\n"
    assert "1.25" not in text

