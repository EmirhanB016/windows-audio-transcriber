import copy

import pytest

from windows_audio_transcriber.errors import TranscriptionError
from windows_audio_transcriber.transcription.merge import merge_segments, render_txt


def results() -> dict:
    return {
        "system": {
            "segments": [
                {"id": 0, "start": 0.0, "end": 1.0, "text": "First."},
                {"id": 1, "start": 2.0, "end": 2.5, "text": "Third."},
            ]
        },
        "microphone": {
            "segments": [
                {"id": 0, "start": 0.5, "end": 0.8, "text": "Second."}
            ]
        },
    }


def test_merge_uses_channel_capture_origins_and_preserves_raw_input() -> None:
    raw = results()
    before = copy.deepcopy(raw)
    merged = merge_segments(raw, {"system": 1_000_000_000, "microphone": 2_000_000_000})

    assert [segment.text for segment in merged] == ["First.", "Second.", "Third."]
    assert merged[1].session_start_ns == 2_500_000_000
    assert raw == before


def test_exact_tie_is_deterministic_system_first() -> None:
    raw = results()
    raw["system"]["segments"] = [{"id": 2, "start": 0, "end": 1, "text": "S"}]
    raw["microphone"]["segments"] = [{"id": 1, "start": 0, "end": 1, "text": "M"}]
    merged = merge_segments(raw, {"system": 0, "microphone": 0})
    assert [segment.source for segment in merged] == ["system", "microphone"]


def test_invalid_segment_range_is_rejected() -> None:
    raw = {"system": {"segments": [{"start": 2, "end": 1, "text": "bad"}]}}
    with pytest.raises(TranscriptionError, match="time range"):
        merge_segments(raw, {"system": 0})


def test_txt_groups_sources_without_timestamps() -> None:
    merged = merge_segments(results(), {"system": 0, "microphone": 0})
    text = render_txt(merged, dual_channel=True)
    assert text == "Sistem\nFirst.\n\nBen\nSecond.\n\nSistem\nThird.\n"
    assert "00:" not in text
    assert "1000000000" not in text


def test_system_only_txt_has_no_repetitive_label() -> None:
    merged = merge_segments({"system": results()["system"]}, {"system": 0})
    assert render_txt(merged, dual_channel=False) == "First.\n\nThird.\n"

