from pathlib import Path
from types import SimpleNamespace

import pytest

from windows_audio_transcriber.audio.capture import ensure_disk_space
from windows_audio_transcriber.errors import DiskSpaceError


def test_insufficient_disk_message_contains_need_and_free(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "windows_audio_transcriber.audio.capture.shutil.disk_usage",
        lambda _: SimpleNamespace(free=100),
    )
    with pytest.raises(DiskSpaceError, match="Insufficient disk space.*Need approximately"):
        ensure_disk_space(tmp_path, 10_000)

