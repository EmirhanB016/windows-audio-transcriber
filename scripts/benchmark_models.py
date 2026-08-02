from __future__ import annotations

import argparse
import sys
from pathlib import Path

from windows_audio_transcriber.benchmark import benchmark_models, write_benchmark
from windows_audio_transcriber.config import SUPPORTED_LANGUAGES, SUPPORTED_MODELS
from windows_audio_transcriber.errors import PrototypeError


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Compare faster-whisper model runtime, RAM, VRAM, and optional-reference WER"
    )
    value.add_argument(
        "--sample",
        action="append",
        nargs="+",
        metavar="VALUE",
        required=True,
        help="Repeat as: NAME AUDIO LANGUAGE [REFERENCE_TXT]",
    )
    value.add_argument("--models", nargs="+", choices=SUPPORTED_MODELS, default=list(SUPPORTED_MODELS))
    value.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    value.add_argument("--compute-type", default="float16")
    value.add_argument("--beam-size", type=int, default=5)
    value.add_argument(
        "--vad-filter", action=argparse.BooleanOptionalAction, default=True
    )
    value.add_argument("--model-cache", type=Path)
    value.add_argument("--output", type=Path, required=True)
    return value


def main() -> int:
    arguments = parser().parse_args()
    samples = []
    for sample in arguments.sample:
        if len(sample) not in (3, 4):
            parser().error(
                "each --sample requires NAME AUDIO LANGUAGE and an optional REFERENCE_TXT"
            )
        name, audio, language = sample[:3]
        reference = sample[3] if len(sample) == 4 else None
        if language not in SUPPORTED_LANGUAGES:
            parser().error(f"unsupported language {language!r}; use en or tr")
        samples.append(
            (name, Path(audio), language, Path(reference) if reference is not None else None)
        )
    try:
        report = benchmark_models(
            samples=samples,
            models=arguments.models,
            device=arguments.device,
            compute_type=arguments.compute_type,
            beam_size=arguments.beam_size,
            vad_filter=arguments.vad_filter,
            model_cache=arguments.model_cache,
        )
        write_benchmark(arguments.output, report)
    except (PrototypeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(arguments.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
