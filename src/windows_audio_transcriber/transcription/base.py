from __future__ import annotations

from typing import Any, Protocol

from windows_audio_transcriber.config import Language


class Transcriber(Protocol):
    def transcribe(self, audio_path: str, language: Language) -> dict[str, Any]: ...

