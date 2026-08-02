# M0 Windows setup and execution

This guide is only for the M0 command-line feasibility prototype. It does not install or describe a GUI, packaged application, live transcript, DOCX export, or any M1+ feature.

## Selected compatibility baseline

The Python dependencies are pinned in `pyproject.toml`:

| Component | Selected version | Compatibility basis |
| --- | --- | --- |
| CPython | 3.12 x64 (3.12.10 used by automated checks) | PyAudioWPatch publishes a CPython 3.12 Windows x64 wheel; faster-whisper and CTranslate2 require Python 3.9+ |
| PyAudioWPatch | 0.2.12.8 | Windows x64 CPython 3.12 wheel; supplies PortAudio/WASAPI loopback support |
| faster-whisper | 1.2.1 | Current pinned model adapter; supports `large-v3`, `turbo`, explicit languages, and local inference |
| CTranslate2 | 4.8.1 | Windows x64 GPU wheel; CUDA 12 execution is supported |
| psutil | 7.1.0 | Windows x64 wheel used only for benchmark RAM measurement |
| pytest | 8.4.1 | Automated unit/integration test runner |
| pytest-cov | 6.2.1 | Optional coverage runner |
| CUDA Toolkit/runtime | 12.8.x (12.8.1 candidate) | CUDA 12.8 adds the required Blackwell/compute capability 12.0 support |
| cuDNN | 9.10.2 for CUDA 12.x | NVIDIA's matrix explicitly supports CUDA 12.8 and Blackwell; faster-whisper requires cuDNN 9 with current CTranslate2 |
| NVIDIA Windows driver | 570.65 minimum for Blackwell + CUDA 12.8; current recommended driver preferred | NVIDIA cuDNN support matrix |
| Microsoft Visual C++ runtime | Visual C++ 2015–2022 Redistributable x64 | Required by the CTranslate2 Windows wheel when not already present |

Compatibility sources:

- <https://pypi.org/project/faster-whisper/1.2.1/>
- <https://github.com/SYSTRAN/faster-whisper#requirements>
- <https://opennmt.net/CTranslate2/installation.html>
- <https://github.com/OpenNMT/CTranslate2/blob/master/CHANGELOG.md>
- <https://pypi.org/project/PyAudioWPatch/0.2.12.8/>
- <https://docs.nvidia.com/cuda/archive/12.8.1/cuda-toolkit-release-notes/>
- <https://docs.nvidia.com/deeplearning/cudnn/backend/v9.10.2/reference/support-matrix.html>

The `CUDA Version` shown by `nvidia-smi` is the newest CUDA driver API supported by the installed driver, not proof that the CUDA Toolkit or required cuBLAS/cuDNN DLLs are installed. A newer driver remains backward compatible with CUDA 12.8 applications.

## 1. Install the runtime

1. Install 64-bit Python 3.12 from <https://www.python.org/downloads/windows/>. Enable neither a global virtual environment nor a different architecture.
2. Install the Microsoft Visual C++ 2015–2022 Redistributable x64 if it is not already installed.
3. Update the NVIDIA driver. RTX 50-series validation requires at least 570.65 on Windows; use a current production driver in practice.
4. Install the CUDA 12.8.x Windows x64 runtime/toolkit from NVIDIA.
5. Install cuDNN 9.10.2 for CUDA 12.x and ensure its `bin` directory is on `PATH` together with the CUDA 12.8 `bin` directory.

Verify the native libraries in a new PowerShell window:

```powershell
nvidia-smi
where.exe cublas64_12.dll
where.exe cudnn64_9.dll
```

Do not proceed with a CUDA model run if either DLL cannot be found. CPU diagnostic execution does not require CUDA but is not the M0 target-GPU acceptance test.

## 2. Create the Python environment

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
python -m pytest
```

Model weights are downloaded by faster-whisper only when a model is first used. Keep the cache outside the repository, for example:

```powershell
$modelCache = Join-Path $env:LOCALAPPDATA "WindowsAudioTranscriber\models"
$sessionRoot = Join-Path $env:LOCALAPPDATA "WindowsAudioTranscriber\sessions"
New-Item -ItemType Directory -Force $modelCache, $sessionRoot
```

Never use the repository as the model cache or session root. `.gitignore` is a defense-in-depth measure, not permission to store private content in the worktree.

## 3. Enumerate and select devices

```powershell
python -m windows_audio_transcriber doctor
python -m windows_audio_transcriber devices
```

Choose an entry whose `source` is `system` and whose name ends in `[Loopback]`. `is_default: true` identifies the loopback corresponding to the current default Windows output. When microphone capture is enabled, separately choose a `microphone` entry. IDs are runtime PortAudio indices and must be refreshed after device changes or reboot if a selection fails.

If no loopback exists, enable a Windows playback endpoint, make it the default if appropriate, play a test sound, and rerun enumeration. If no microphone exists, either use `--no-microphone` or connect/enable an input device.

## 4. Run the required 10-minute dual capture

Obtain consent and close applications whose sound should not be recorded. Wear headphones to avoid acoustic system-audio bleed into the microphone. Replace `<LOOPBACK_ID>` and `<MIC_ID>` with current IDs:

```powershell
python -m windows_audio_transcriber record `
  --output-root $sessionRoot `
  --system-device <LOOPBACK_ID> `
  --system-language tr `
  --microphone `
  --microphone-device <MIC_ID> `
  --microphone-language tr `
  --duration 600
```

For an English system-audio/Turkish microphone experiment, set `--system-language en --microphone-language tr`. To disable microphone capture, use `--no-microphone` and omit `--microphone-device`. If `--duration` is omitted, press Ctrl+C once to finish cleanly.

The command prints the new session directory. It contains independent `capture/system_raw.wav` and, when enabled, `capture/microphone_raw.wav` files plus an atomically replaced `session.json`. The prototype never creates a mixed raw file.

Validate both finalized WAV files:

```powershell
$session = "<PRINTED_SESSION_DIRECTORY>"
python -m windows_audio_transcriber validate --session $session
```

Record the JSON result and manually listen to permission-safe excerpts. Confirm that files are distinct, PCM/uncompressed, readable, have expected channel/rate metadata and approximately 600-second frame-derived duration, and that `missing_or_overflowed_blocks` is zero for each channel in `session.json`.

## 5. Transcribe only after recording

The CLI rejects `preparing` or `recording` manifests. A finalized session can be processed with explicit per-channel languages already stored in its manifest:

```powershell
python -m windows_audio_transcriber transcribe `
  --session $session `
  --model large-v3 `
  --device cuda `
  --compute-type float16 `
  --beam-size 5 `
  --model-cache $modelCache

python -m windows_audio_transcriber merge --session $session
```

Successful transcription prints a JSON object with `"status": "completed"` and the new run directory. Every attempt has a durable `transcription/<run-id>/run.json`. Channel JSON paths become the session's current successful result only after every active channel and the final manifest commit succeed.

If a prior attempt is `processing`, `failed`, or `cancelled` and no Python process remains, retry explicitly:

```powershell
python -m windows_audio_transcriber transcribe `
  --session $session `
  --model turbo `
  --device cuda `
  --compute-type float16 `
  --beam-size 5 `
  --model-cache $modelCache `
  --local-files-only `
  --retry
```

`--retry` never edits raw WAVs or overwrites a previous successful run. It marks stale/orphaned run evidence as failed, returns the session to its last safe `recorded` or `completed` state, and starts a new UUID-named run. Do not use it while another transcription process is active.

The measured M0 defaults enable Silero VAD with threshold `0.5`, negative threshold `0.35`, minimum speech `250 ms`, minimum silence `500 ms`, speech padding `400 ms`, and `condition_on_previous_text=False`. Decoder defaults remain `no_speech_threshold=0.6`, `log_prob_threshold=-1.0`, `compression_ratio_threshold=2.4`, `repetition_penalty=1.0`, and `no_repeat_ngram_size=0`. These values removed silence hallucinations from the documented private 60-second comparison while retaining detected system speech and the verified microphone phrase. This is feasibility evidence, not a general accuracy claim.

All values can be recorded explicitly for a controlled comparison:

```powershell
python -m windows_audio_transcriber transcribe `
  --session $session `
  --model turbo `
  --device cuda `
  --compute-type float16 `
  --beam-size 5 `
  --vad-filter `
  --vad-threshold 0.5 `
  --vad-neg-threshold 0.35 `
  --vad-min-speech-ms 250 `
  --vad-min-silence-ms 500 `
  --vad-speech-pad-ms 400 `
  --no-condition-on-previous-text `
  --no-speech-threshold 0.6 `
  --log-prob-threshold -1.0 `
  --compression-ratio-threshold 2.4 `
  --repetition-penalty 1.0 `
  --no-repeat-ngram-size 0 `
  --model-cache $modelCache `
  --local-files-only
```

Use `--no-vad-filter` only for an explicit experiment. The adapter does not expose `hallucination_silence_threshold` in M0 because faster-whisper requires word timestamps for that control, and word alignment is intentionally disabled after a verified faster-whisper 1.2.1 empty-alignment crash.

Each active channel receives its own `*_segments.json`. These files preserve raw segment text, token/timing/model fields, explicit language, inference settings, normalized-input/VAD metadata, runtime versions, and provenance paths. Merge outputs are stored in the selected transcription run directory as `merged_raw.json` and `transcript.txt`, so reprocessing does not overwrite an earlier comparison. The JSON retains internal timing; TXT contains chronological `Sistem`/`Ben` blocks without timestamps. A system-only recording renders plain text without repetitive labels.

To run the speed candidate instead, repeat transcription with `--model turbo`; a new run directory is created and prior raw audio/results remain present. Run `merge` afterward to render the latest run.

## 6. Benchmark `large-v3` and `turbo`

Prepare permissioned audio plus manually verified UTF-8 reference TXT files outside Git. The same audio/reference pairs must be used for both models:

```powershell
python scripts\benchmark_models.py `
  --sample english "D:\private-eval\english.wav" en "D:\private-eval\english-reference.txt" `
  --sample turkish "D:\private-eval\turkish.wav" tr "D:\private-eval\turkish-reference.txt" `
  --models large-v3 turbo `
  --device cuda `
  --compute-type float16 `
  --beam-size 5 `
  --model-cache $modelCache `
  --output "D:\private-eval\m0-model-comparison.benchmark.json"
```

The report records model/sample/language, WER edit counts, runtime, peak process RAM, peak process VRAM when `nvidia-smi` exposes per-process memory, hardware, driver, and library versions. `peak_vram_mib: null` means Windows/NVIDIA did not expose a usable per-process value; do not report it as zero. Benchmark JSON contains hypotheses and is private transcript data.

## Troubleshooting

- **Missing audio device:** rerun `devices`, enable the endpoint in Windows Sound settings, and use its current ID. The CLI never silently changes selection.
- **Missing GPU libraries:** ensure `cublas64_12.dll` and `cudnn64_9.dll` resolve in the same new shell that launches Python. Do not mix CUDA 13-only cuDNN files with the selected CUDA 12 runtime.
- **`Library cublas64_12.dll is not found or cannot be loaded`:** the NVIDIA driver and model can initialize without the CUDA 12 cuBLAS runtime, but inference fails lazily when faster-whisper consumes its segment generator. Install/repair the CUDA 12.8 runtime or add its `bin` directory to the launching shell's `PATH`, reopen PowerShell, confirm `where.exe cublas64_12.dll`, then use `transcribe --retry`.
- **GPU out of memory:** close GPU-heavy applications and retry one channel/model at a time. M0 already processes channels sequentially. Do not silently switch model or compute type.
- **CPU diagnostic:** explicitly pass `--device cpu --compute-type int8`. This does not satisfy the target-GPU M0 gate and may be slow.
- **Insufficient disk:** select a drive with more free space or free space. The recorder estimates PCM bytes plus a configurable 256 MiB safety reserve before opening streams.
- **Interrupted model download:** leave the cache in place, verify free space/network, and rerun the identical command. faster-whisper/Hugging Face can reuse valid cached files; `--local-files-only` deliberately refuses downloading.
- **Interrupted/stale transcription:** verify Task Manager shows no relevant Python process, then use `transcribe --retry`. A failed/cancelled run is retained in both `session.json` and its own `run.json`; the session returns to `recorded` when no earlier successful transcript exists.
- **Interrupted recording process:** inspect `session.json`. A hard-killed session remains visibly nonterminal with last checkpointed counters and paths. M0 does not promise repair of a stale WAV header after a hard kill; production repair/finalization belongs to M2.

## Privacy check

Before any commit:

```powershell
git status --short
git diff --cached --name-only
git ls-files "*.wav" "*.mp3" "*.flac" "*session.json" "*_segments.json" "*transcript.txt" "*.benchmark.json"
```

The final command must print nothing. Never stage real recordings, references, hypotheses, raw segment JSON, manifests, model/cache files, or content-bearing logs.
