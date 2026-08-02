from windows_audio_transcriber.transcription.faster_whisper_adapter import (
    _looks_like_download_failure,
    _looks_like_gpu_runtime_failure,
)


def test_gpu_library_errors_are_recognized() -> None:
    assert _looks_like_gpu_runtime_failure(OSError("cudnn_ops64_9.dll was not found"))


def test_interrupted_download_errors_are_recognized() -> None:
    assert _looks_like_download_failure(RuntimeError("incomplete HuggingFace snapshot download"))

