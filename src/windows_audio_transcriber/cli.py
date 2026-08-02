from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from windows_audio_transcriber.application import (
    merge_session,
    record_session,
    runtime_snapshot,
    transcribe_session,
    validate_session_wavs,
)
from windows_audio_transcriber.audio.pyaudio_backend import PyAudioWASAPIBackend
from windows_audio_transcriber.config import (
    SUPPORTED_LANGUAGES,
    SUPPORTED_MODELS,
    RecordingConfig,
    TranscriptionConfig,
)
from windows_audio_transcriber.errors import PrototypeError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wat-m0",
        description="M0 Windows WASAPI/faster-whisper feasibility CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("devices", help="List WASAPI loopbacks and microphones")

    record = subparsers.add_parser("record", help="Record separate PCM WAV channels")
    record.add_argument("--output-root", type=Path, required=True)
    record.add_argument("--system-device", type=int, required=True)
    record.add_argument("--system-language", choices=SUPPORTED_LANGUAGES, required=True)
    record.add_argument("--microphone", action=argparse.BooleanOptionalAction, default=False)
    record.add_argument("--microphone-device", type=int)
    record.add_argument("--microphone-language", choices=SUPPORTED_LANGUAGES, default="tr")
    record.add_argument(
        "--duration",
        type=float,
        help="Seconds to record; omit and press Ctrl+C to finish",
    )
    record.add_argument("--frames-per-buffer", type=int, default=1024)
    record.add_argument("--minimum-free-mib", type=int, default=256)

    validate = subparsers.add_parser("validate", help="Validate a session's PCM WAV files")
    validate.add_argument("--session", type=Path, required=True)

    transcribe = subparsers.add_parser(
        "transcribe", help="Transcribe finalized channels independently"
    )
    transcribe.add_argument("--session", type=Path, required=True)
    transcribe.add_argument("--model", choices=SUPPORTED_MODELS, required=True)
    transcribe.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    transcribe.add_argument("--compute-type", default="float16")
    transcribe.add_argument("--beam-size", type=int, default=5)
    transcribe.add_argument(
        "--vad-filter", action=argparse.BooleanOptionalAction, default=True
    )
    transcribe.add_argument("--vad-threshold", type=float, default=0.5)
    transcribe.add_argument("--vad-neg-threshold", type=float, default=0.35)
    transcribe.add_argument("--vad-min-speech-ms", type=int, default=250)
    transcribe.add_argument("--vad-min-silence-ms", type=int, default=500)
    transcribe.add_argument("--vad-speech-pad-ms", type=int, default=400)
    transcribe.add_argument(
        "--condition-on-previous-text",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    transcribe.add_argument("--no-speech-threshold", type=float, default=0.6)
    transcribe.add_argument("--log-prob-threshold", type=float, default=-1.0)
    transcribe.add_argument("--compression-ratio-threshold", type=float, default=2.4)
    transcribe.add_argument("--repetition-penalty", type=float, default=1.0)
    transcribe.add_argument("--no-repeat-ngram-size", type=int, default=0)
    transcribe.add_argument("--initial-prompt")
    transcribe.add_argument("--model-cache", type=Path)
    transcribe.add_argument("--local-files-only", action="store_true")
    transcribe.add_argument(
        "--retry",
        action="store_true",
        help="Preserve and recover a stale/failed transcription run, then start a new run",
    )

    merge = subparsers.add_parser("merge", help="Create internal JSON and timestamp-free TXT")
    merge.add_argument("--session", type=Path, required=True)

    subparsers.add_parser("doctor", help="Print a privacy-safe runtime snapshot")
    return parser


def _device_payload() -> list[dict[str, object]]:
    backend = PyAudioWASAPIBackend()
    try:
        return [device.to_dict() for device in backend.enumerate_devices()]
    finally:
        backend.close()


def run(arguments: argparse.Namespace) -> int:
    if arguments.command == "devices":
        devices = _device_payload()
        if not any(item["source"] == "system" for item in devices):
            raise PrototypeError(
                "No WASAPI loopback device was found. Enable a Windows playback device, "
                "play a test sound, and retry."
            )
        print(json.dumps(devices, ensure_ascii=False, indent=2))
        return 0
    if arguments.command == "record":
        config = RecordingConfig(
            output_root=arguments.output_root,
            system_device_id=arguments.system_device,
            system_language=arguments.system_language,
            microphone_enabled=arguments.microphone,
            microphone_device_id=arguments.microphone_device,
            microphone_language=arguments.microphone_language,
            duration_seconds=arguments.duration,
            frames_per_buffer=arguments.frames_per_buffer,
            minimum_free_bytes=arguments.minimum_free_mib * 1024 * 1024,
        )
        backend = PyAudioWASAPIBackend()
        try:
            session = record_session(backend, config)
        finally:
            backend.close()
        print(session)
        return 0
    if arguments.command == "validate":
        print(
            json.dumps(
                validate_session_wavs(arguments.session), ensure_ascii=False, indent=2
            )
        )
        return 0
    if arguments.command == "transcribe":
        config = TranscriptionConfig(
            model=arguments.model,
            device=arguments.device,
            compute_type=arguments.compute_type,
            beam_size=arguments.beam_size,
            vad_filter=arguments.vad_filter,
            vad_threshold=arguments.vad_threshold,
            vad_neg_threshold=arguments.vad_neg_threshold,
            vad_min_speech_duration_ms=arguments.vad_min_speech_ms,
            vad_min_silence_duration_ms=arguments.vad_min_silence_ms,
            vad_speech_pad_ms=arguments.vad_speech_pad_ms,
            condition_on_previous_text=arguments.condition_on_previous_text,
            no_speech_threshold=arguments.no_speech_threshold,
            log_prob_threshold=arguments.log_prob_threshold,
            compression_ratio_threshold=arguments.compression_ratio_threshold,
            repetition_penalty=arguments.repetition_penalty,
            no_repeat_ngram_size=arguments.no_repeat_ngram_size,
            initial_prompt=arguments.initial_prompt,
            model_cache=arguments.model_cache,
            local_files_only=arguments.local_files_only,
        )
        run_directory = transcribe_session(
            arguments.session, config, retry=arguments.retry
        )
        print(
            json.dumps(
                {"status": "completed", "run_directory": str(run_directory)},
                ensure_ascii=False,
            )
        )
        return 0
    if arguments.command == "merge":
        merged_json, transcript_txt = merge_session(arguments.session)
        print(json.dumps({"merged_json": str(merged_json), "txt": str(transcript_txt)}))
        return 0
    if arguments.command == "doctor":
        print(json.dumps(runtime_snapshot(), ensure_ascii=False, indent=2))
        return 0
    raise AssertionError(f"Unhandled command: {arguments.command}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        return run(arguments)
    except PrototypeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
