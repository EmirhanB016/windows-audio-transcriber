from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psutil

from windows_audio_transcriber.config import Language, TranscriptionConfig
from windows_audio_transcriber.transcription.faster_whisper_adapter import (
    FasterWhisperTranscriber,
    runtime_versions,
)


def normalize_words(text: str, language: Language) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text)
    if language == "tr":
        normalized = normalized.replace("I", "ı").replace("İ", "i").lower()
    else:
        normalized = normalized.casefold()
    normalized = "".join(
        " " if unicodedata.category(character).startswith(("P", "S")) else character
        for character in normalized
    )
    return normalized.split()


def word_error_details(reference: str, hypothesis: str, language: Language) -> dict[str, Any]:
    expected = normalize_words(reference, language)
    actual = normalize_words(hypothesis, language)
    rows = len(expected) + 1
    columns = len(actual) + 1
    distance = [[0] * columns for _ in range(rows)]
    operations = [[""] * columns for _ in range(rows)]
    for row in range(1, rows):
        distance[row][0] = row
        operations[row][0] = "delete"
    for column in range(1, columns):
        distance[0][column] = column
        operations[0][column] = "insert"
    for row in range(1, rows):
        for column in range(1, columns):
            if expected[row - 1] == actual[column - 1]:
                distance[row][column] = distance[row - 1][column - 1]
                operations[row][column] = "equal"
                continue
            choices = (
                (distance[row - 1][column - 1] + 1, "substitute"),
                (distance[row - 1][column] + 1, "delete"),
                (distance[row][column - 1] + 1, "insert"),
            )
            distance[row][column], operations[row][column] = min(
                choices, key=lambda item: (item[0], item[1])
            )
    counts = {"substitutions": 0, "deletions": 0, "insertions": 0}
    row, column = len(expected), len(actual)
    while row or column:
        operation = operations[row][column]
        if operation == "equal":
            row -= 1
            column -= 1
        elif operation == "substitute":
            counts["substitutions"] += 1
            row -= 1
            column -= 1
        elif operation == "delete":
            counts["deletions"] += 1
            row -= 1
        elif operation == "insert":
            counts["insertions"] += 1
            column -= 1
        else:
            break
    errors = distance[-1][-1]
    wer = errors / len(expected) if expected else (0.0 if not actual else 1.0)
    return {
        "wer": wer,
        "reference_words": len(expected),
        "hypothesis_words": len(actual),
        "errors": errors,
        **counts,
    }


def _process_gpu_memory_mib(pid: int) -> float | None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,used_gpu_memory",
                "--format=csv,noheader,nounits",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    total = 0.0
    found = False
    for line in completed.stdout.splitlines():
        match = re.match(r"\s*(\d+)\s*,\s*([\d.]+)", line)
        if match and int(match.group(1)) == pid:
            total += float(match.group(2))
            found = True
    return total if found else None


@dataclass(slots=True)
class ResourcePeak:
    peak_ram_mib: float = 0.0
    peak_vram_mib: float | None = None


class ResourceMonitor:
    def __init__(self, interval_seconds: float = 0.1):
        self.interval_seconds = interval_seconds
        self.peak = ResourcePeak()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> "ResourceMonitor":
        process = psutil.Process(os.getpid())

        def sample() -> None:
            while not self._stop.is_set():
                try:
                    rss = process.memory_info().rss / (1024**2)
                    self.peak.peak_ram_mib = max(self.peak.peak_ram_mib, rss)
                except psutil.Error:
                    pass
                gpu = _process_gpu_memory_mib(process.pid)
                if gpu is not None:
                    self.peak.peak_vram_mib = max(self.peak.peak_vram_mib or 0.0, gpu)
                self._stop.wait(self.interval_seconds)

        self._thread = threading.Thread(target=sample, name="benchmark-resources", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        assert self._thread is not None
        self._thread.join(timeout=5)


def hardware_snapshot() -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu": platform.processor(),
        "ram_mib": round(psutil.virtual_memory().total / (1024**2), 1),
        "gpu": None,
    }
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv,noheader,nounits",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if completed.returncode == 0:
            snapshot["gpu"] = completed.stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        pass
    return snapshot


def benchmark_models(
    samples: list[tuple[str, Path, Language, Path | None]],
    models: list[str],
    device: str,
    compute_type: str,
    beam_size: int,
    vad_filter: bool,
    model_cache: Path | None,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at_epoch_seconds": time.time(),
        "hardware": hardware_snapshot(),
        "runtime_versions": runtime_versions(),
        "settings": {
            "device": device,
            "compute_type": compute_type,
            "beam_size": beam_size,
            "vad_filter": vad_filter,
        },
        "results": [],
    }
    for model_name in models:
        config = TranscriptionConfig(
            model=model_name,  # type: ignore[arg-type]
            device=device,  # type: ignore[arg-type]
            compute_type=compute_type,
            beam_size=beam_size,
            vad_filter=vad_filter,
            model_cache=model_cache,
        )
        with ResourceMonitor() as load_resources:
            load_started = time.perf_counter()
            transcriber = FasterWhisperTranscriber(config)
            load_seconds = time.perf_counter() - load_started
        for name, audio_path, language, reference_path in samples:
            reference = (
                reference_path.read_text(encoding="utf-8")
                if reference_path is not None
                else None
            )
            with ResourceMonitor() as resources:
                result = transcriber.transcribe(str(audio_path), language)
            hypothesis = " ".join(
                str(segment.get("text", "")).strip() for segment in result["segments"]
            ).strip()
            report["results"].append(
                {
                    "sample": name,
                    "audio_path": str(audio_path.resolve()),
                    "reference_path": (
                        str(reference_path.resolve()) if reference_path is not None else None
                    ),
                    "language": language,
                    "model": model_name,
                    "model_load_seconds": load_seconds,
                    "transcription_seconds": result["duration_seconds"],
                    "peak_ram_mib": max(
                        load_resources.peak.peak_ram_mib, resources.peak.peak_ram_mib
                    ),
                    "peak_vram_mib": max(
                        value
                        for value in (
                            load_resources.peak.peak_vram_mib,
                            resources.peak.peak_vram_mib,
                        )
                        if value is not None
                    )
                    if any(
                        value is not None
                        for value in (
                            load_resources.peak.peak_vram_mib,
                            resources.peak.peak_vram_mib,
                        )
                    )
                    else None,
                    "wer": (
                        word_error_details(reference, hypothesis, language)
                        if reference is not None
                        else None
                    ),
                    "hypothesis": hypothesis,
                }
            )
        del transcriber
    return report


def write_benchmark(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
