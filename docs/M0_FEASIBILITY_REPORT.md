# M0 feasibility report

**Status:** prototype implementation and synthetic verification complete; target-GPU inference is now verified, but the overall M0 exit gate is not complete.

**Evidence date:** 2026-08-02 (Europe/Istanbul)

## Implemented prototype

- Windows-only PyAudioWPatch adapter enumerates WASAPI loopbacks and microphone inputs behind an `AudioBackend` protocol.
- CLI device IDs select the system loopback and optional microphone independently.
- Independent capture workers own separate native streams and PCM WAV writers; no mixed-file path exists.
- Atomic `session.json` checkpoints record schema, configuration, absolute file paths, channel enablement/languages, monotonic starts, format, blocks/frames/bytes, overflow/error counters, outputs, and state.
- Transcription is rejected until capture status is `recorded` or a previous run is `completed`.
- faster-whisper adapter supports explicit `en`/`tr`, `large-v3`/`turbo`, CUDA/CPU choice, model cache, validated mono 16 kHz model input, raw JSON segments, and actionable CUDA/download/audio errors.
- The M0 adapter requests segment timestamps only. It does not request word timestamps, avoiding faster-whisper 1.2.1's invalid empty word-alignment indexing on a valid silence/tail condition while preserving the configured VAD choice.
- Measured M0 defaults enable Silero VAD (`0.5` threshold, `0.35` negative threshold, `250 ms` minimum speech, `500 ms` minimum silence, `400 ms` padding), disable previous-text conditioning, and retain upstream decoder thresholds/repetition controls. Segment results record normalized shape, VAD regions, and generated/retained counts.
- Each transcription attempt now creates a durable `run.json` before model work, checkpoints its stage, commits channel paths only after full success, and finalizes failure/cancellation back to a retryable `recorded` state (or the prior mergeable `completed` state).
- `transcribe --retry` preserves stale, failed, cancelled, orphaned, and previously successful run evidence while creating a new run ID; it never rewrites raw WAV files.
- Merge maps channel offsets using M0 capture start references, uses a stable deterministic tie-break, preserves timestamps in JSON, and omits timestamps from UTF-8 TXT.
- Benchmark tooling measures runtime, WER, RAM, and VRAM when available without committing inputs/results.

Production clock-drift analysis, pause/resume, hard-crash WAV repair, long-recording durability, worker-process inference isolation, fallback policy, GUI, DOCX, history, deletion UX, and packaging remain assigned to later milestones.

## Automated evidence

Executed with workspace-local CPython 3.12.10 on Windows:

```text
python -m compileall -q src scripts tests
python -m pytest
```

Result after the silence-hallucination fix: **51 passed in 1.45 seconds**. Tests use generated in-memory PCM and temporary directories; no real recording or transcript fixture is committed. Coverage includes configuration, session state/atomic recovery authority, invalid transitions, independent fake capture/WAV identity, WAV validation, post-recording guard, explicit channel languages, raw JSON, chronological merge/ties, timestamp-free labeled TXT, Turkish Unicode, WER normalization/counts, disk errors, model acquisition/initialization failure, lazy segment-generator failure, 48 kHz stereo complete silence, stereo-to-mono/resampling with a synthetic silent tail, separated short speech regions, generic repeated low-confidence hallucination filtering, actionable empty normalized input, completed-system-result preservation after microphone failure, versioned quality settings, run-scoped merge preservation, segment/manifest persistence failure, cancellation, unexpected exceptions, stale legacy recovery, explicit retry, prior-success preservation, CLI stderr/nonzero exit, and raw-WAV hash preservation after every failure class.

## Read-only Windows/hardware evidence

Detected host:

- OS: Windows 11, build `10.0.26200` (platform API)
- CPU: AMD64 Family 26 Model 68, 8 physical / 16 logical cores
- RAM: 30.91 GiB
- GPU: NVIDIA GeForce RTX 5070 Ti, 16,303 MiB
- NVIDIA driver: 610.74; driver CUDA API: 13.3
- Python used for checks: CPython 3.12.10 x64
- PyAudioWPatch used for enumeration: 0.2.12.8
- `nvcc`: not installed/found
- faster-whisper 1.2.1 and CTranslate2 4.8.1: Windows wheels installed and imported successfully
- CTranslate2 CUDA capability probe: one CUDA device; advertised compute types `bfloat16`, `float16`, `float32`, `int8`, `int8_bfloat16`, `int8_float16`, and `int8_float32`
- CUDA inference: `turbo` completed on the RTX 5070 Ti with float16 using CUDA 12.8 cuBLAS, cuDNN 9.10.2, faster-whisper 1.2.1, CTranslate2 4.8.1, and NVIDIA driver 610.74
- CUDA DLL discovery used `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin` and `C:\Program Files\NVIDIA\CUDNN\v9.10\bin\12.9`; `nvcc` remains unnecessary for wheel-based runtime inference and was not used

Read-only `devices` command passed and found:

- default system endpoint: device 17, `Kulaklıklar (HyperX Cloud III) [Loopback]`, 48 kHz stereo;
- additional loopbacks: NVIDIA display audio and Realtek USB digital output;
- default Windows input alias: device 1, `Mikrofon (HyperX Cloud III)`, MME, 44.1 kHz stereo;
- reference WASAPI microphone candidate: device 15, `Mikrofon (HyperX Cloud III)`, 48 kHz stereo;
- additional Windows/PortAudio microphone aliases were also enumerated and their real host APIs are reported rather than mislabeled as WASAPI.

Device IDs are ephemeral and are evidence for this run only.

## Transcription-state incident and recovery

Affected session: `b2bb739e-d1dd-4c25-aeec-dba7bc18a606`.

The legacy flow committed session status `processing` before creating durable run metadata. It caught `Exception` only and had no stale-run retry transition. An interruption or host-level termination during the first model acquisition therefore left no error record, an empty orphan directory (`a4018cec-2bad-49d6-947a-39226718d416`), and a permanently blocked session. Hugging Face unauthenticated-request and Windows symlink messages were informational warnings, not the error.

The original termination mechanism cannot be reconstructed because the old flow persisted neither an exit code nor a run record, and no matching Windows application-crash event was present. The model cache timestamps show the download proceeded after `processing` was committed. A controlled local-cache diagnostic established the next concrete runtime blocker: model initialization succeeds, but consuming the first faster-whisper segment raises `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded`.

Recovery evidence:

- original `session.json` was preserved as `session.pre-recovery.20260802.json`;
- the empty orphan run was preserved and received a failed `run.json` with stage `stale_processing_recovered`;
- a local-cache `turbo --retry` attempt created a separate failed run and returned exit code 2 with the actionable cuBLAS error;
- session status is now `recorded`, active run is null, and another explicit retry is allowed;
- system WAV remains 11,530,284 bytes, SHA-256 `37AA6AC7BA24F89C8C48B01F84AF0690B5E4C31180439EB5297B66C2D3206049`;
- microphone WAV remains 11,522,092 bytes, SHA-256 `011B92541F7D09AA9D9066728EDE153A928CAAC259E55BD1AB39C5308EC23FEC`;
- post-recovery validation still reports PCM 48 kHz stereo, 60.053 seconds system and 60.011 seconds microphone.

This 60-second dual-channel recording had zero reported missing blocks and was manually listened to by the user, but it does not satisfy the required 10-minute M0 capture gate.

## Real-inference defect and successful retry

The first run after installing CUDA 12.8 cuBLAS and cuDNN completed and persisted the system channel, then failed while consuming the microphone segment generator. The valid microphone WAV decoded as 704 PyAV frames from PCM 48 kHz stereo/16-bit input and normalized to a finite mono float32 array with shape `(960171,)` at 16 kHz. Decode, stereo-to-mono conversion, and resampling therefore completed successfully.

The full traceback ended in faster-whisper 1.2.1 `transcribe.py`, `find_alignment`, at `jump_times = time_indices[jumps] / self.tokens_per_second`. For one word-alignment result, `result.alignments` was empty, so `time_indices` had length zero while padding `np.diff(text_indices)` created a one-element boolean `jumps` mask. The mismatch raised the NumPy `IndexError`. This was upstream word-timestamp generator iteration, not application-side indexing. VAD enabled completed the same input, but VAD disabled also completed once unnecessary word timestamps were not requested, so the adapter retained the caller's VAD setting.

After the adapter fix and automated verification, real `turbo` CUDA float16 transcription was retried with VAD disabled. Run `1214081b-ead1-41d4-b2eb-bd2ab6d00c3b` completed both system and microphone channels with explicit `tr`, and the session reached `completed`. The previously completed system result from failed run `03636f97-a252-4071-9613-242ea8207f60` remains present. Both raw WAV SHA-256 hashes remain byte-identical to the values recorded above. This passes the target-GPU feasibility criterion, but it does not satisfy the still-open English, 10-minute capture, model-comparison, WER/resource, or merge gates.

## Silence-hallucination comparison

The no-VAD run divided each input into 30-second decoder windows and emitted five unspoken repeated subtitle-like phrases. The final system and microphone segments extended toward 89.98 seconds even though the WAVs ended near 60 seconds; their clamped source intervals contained only 53 ms at approximately -110 dBFS and 11 ms at approximately -87 dBFS. The first two microphone hallucination windows were also mostly silence/noise, while the verified microphone speech was concentrated at 31.7–38.7 seconds. Model `no_speech_prob` was `0.0` and average log probabilities were not low enough for decoder thresholds to identify these hallucinations reliably.

Every comparison used a new UUID run directory:

- No VAD: three repeated hallucinations on system, two on microphone, and one genuine microphone segment; real system speech was replaced by hallucinated text.
- Upstream/default VAD: zero repeated hallucinations; fourteen coherent system segments and the genuine microphone phrase remained.
- Tuned VAD plus previous-text conditioning disabled: zero repeated hallucinations; thirteen coherent system segments and the genuine microphone phrase with punctuation remained.
- Stricter `no_speech_threshold=0.5`, `log_prob_threshold=-0.8`, repetition penalty `1.1`, and no-repeat trigram `3`: zero repeated hallucinations, but several real system words/punctuation changed and microphone punctuation regressed, so these stricter decoder controls were rejected as defaults.

The solution is generic: VAD limits inference to detected speech and the adapter discards generated segments that do not overlap those same speech regions. It never matches or blacklists a phrase. Complete-silence synthetic input produces zero retained text segments. Because no manually verified system reference exists, these observations select an M0 experiment default only; they do not complete the general accuracy or quality gate.

Final selected-config run `ff605aad-ed15-44ae-bba3-46e8ab308ead` completed both channels and wrote run-scoped `merged_raw.json` and `transcript.txt`. The merged comparison contains the verified microphone phrase and no occurrences of the suspected repeated phrase. Manual transcript review is still required.

## Unverified required evidence

The following remain intentionally unclaimed:

- permission/provenance details for private English and Turkish evaluation samples;
- 10-minute simultaneous system/microphone capture and zero missing-block result;
- manual listening and 10-minute WAV duration/content validation;
- local English and Turkish faster-whisper runs with explicit languages;
- `large-v3` versus `turbo` WER/runtime/RAM/VRAM comparison on identical verified references;
- a real dual-channel labeled merge based on those model outputs.

Consequently, the overall M0 exit gate remains open despite the verified M0.7 target-GPU criterion. M1 must not start.

## Known limitations

- PyAudioWPatch device IDs are runtime indices, not durable Windows endpoint identifiers.
- M0 detects read/overflow errors exposed by PortAudio but cannot prove every hardware discontinuity.
- Disk capacity is checked before capture; continuous disk-pressure monitoring belongs to M2.
- Start references capture thread/read start skew; independent-device drift and production timeline correction are deferred to M2/M6.
- Ctrl+C finalizes normal WAV files, but a force-killed process may leave a stale WAV header. The manifest remains recoverable; audio repair is deferred to M2.
- Benchmark VRAM may be `null` under Windows WDDM when per-process memory is unavailable.
- Model download retry relies on the upstream Hugging Face cache; production progress/cancel/integrity UX belongs to M7.
- A force-killed transcription cannot finalize itself; the explicit `--retry` path reconciles preserved stale/orphaned evidence after the user confirms no process remains.
- CPU execution is an explicit diagnostic option, not a validated production fallback or performance promise.
- No GUI, live transcription, translation, diarization, summary, DOCX, session history, deletion workflow, or packaged executable exists.
