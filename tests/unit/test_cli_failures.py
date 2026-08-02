from windows_audio_transcriber.cli import build_parser, main
from windows_audio_transcriber.errors import GPUUnavailableError


def test_cli_failure_has_nonzero_exit_and_visible_stderr(monkeypatch, capsys) -> None:
    def fail(*_args, **_kwargs):
        raise GPUUnavailableError(
            "Library cublas64_12.dll is not found; install CUDA 12 cuBLAS and retry."
        )

    monkeypatch.setattr("windows_audio_transcriber.cli.transcribe_session", fail)
    exit_code = main(
        [
            "transcribe",
            "--session",
            "finalized-session",
            "--model",
            "turbo",
            "--device",
            "cuda",
            "--compute-type",
            "float16",
        ]
    )
    output = capsys.readouterr()
    assert exit_code != 0
    assert "error:" in output.err
    assert "cublas64_12.dll" in output.err
    assert output.out == ""


def test_transcription_quality_options_are_exposed_by_cli() -> None:
    arguments = build_parser().parse_args(
        [
            "transcribe",
            "--session",
            "finalized-session",
            "--model",
            "turbo",
            "--vad-filter",
            "--vad-threshold",
            "0.55",
            "--vad-min-speech-ms",
            "250",
            "--vad-min-silence-ms",
            "500",
            "--vad-speech-pad-ms",
            "300",
            "--no-condition-on-previous-text",
            "--no-speech-threshold",
            "0.5",
            "--log-prob-threshold",
            "-0.8",
            "--repetition-penalty",
            "1.1",
            "--no-repeat-ngram-size",
            "3",
        ]
    )

    assert arguments.vad_filter is True
    assert arguments.vad_threshold == 0.55
    assert arguments.vad_min_speech_ms == 250
    assert arguments.vad_min_silence_ms == 500
    assert arguments.vad_speech_pad_ms == 300
    assert arguments.condition_on_previous_text is False
    assert arguments.no_speech_threshold == 0.5
    assert arguments.log_prob_threshold == -0.8
    assert arguments.repetition_penalty == 1.1
    assert arguments.no_repeat_ngram_size == 3
