# Architecture

## Status and architectural principles

This is the proposed MVP architecture for Windows Audio Transcriber. It refines, but does not replace, the approved product scope in [`PROJECT_PLAN.md`](PROJECT_PLAN.md). Technical choices not yet proven on target hardware are assigned to the appropriate validation milestone in [`TASKS.md`](../TASKS.md). M0 is intentionally limited to a 2–4 day command-line feasibility prototype; production hardening remains in M2–M7.

Principles:

- Preserve system and microphone audio as independent, immutable raw inputs.
- Capture first; transcribe only after recording ends.
- Keep session content and inference local.
- Keep the Qt event loop free of blocking capture, file I/O, and inference.
- Make crashes and partial failures observable and recoverable.
- Separate durable domain state from UI widgets and external libraries.
- Retain raw data and make deletion explicit.

## Proposed Python and PySide6 architecture

The application remains a single Python product with replaceable adapters around Windows audio, faster-whisper, storage, and export.

```mermaid
flowchart LR
    UI["PySide6 UI\nmain thread"] --> APP["Application services\nsession orchestration"]
    APP --> DEV["Audio device adapter\nWASAPI / PyAudioWPatch"]
    APP --> SYS["System capture worker"]
    APP --> MIC["Microphone capture worker"]
    SYS --> RAW1["system_raw.wav"]
    MIC --> RAW2["microphone_raw.wav"]
    APP --> MAN["Session repository\nmanifest + derived index"]
    APP --> JOB["Transcription job runner\nworker process"]
    JOB --> FW["faster-whisper adapter"]
    FW --> SEG["raw segment JSON"]
    SEG --> MERGE["Timeline mapper + merger"]
    MERGE --> EDIT["Raw presentation + edited transcript"]
    EDIT --> EXP["TXT / DOCX exporters"]
```

Suggested package boundaries for later implementation:

```text
src/windows_audio_transcriber/
├── application/       # use cases, commands, orchestration
├── domain/            # session states, channel/timeline/segment models
├── audio/             # device and recorder ports plus WASAPI adapter
├── transcription/     # faster-whisper adapter, job protocol, merger
├── persistence/       # manifests, session index, atomic writes, recovery
├── export/            # TXT and DOCX adapters
├── ui/                # PySide6 views/view-models and signal bridges
└── common/            # typed errors, logging, paths, platform checks
```

Domain/application code should depend on small interfaces, not on Qt widgets, PyAudioWPatch objects, faster-whisper models, or SQLite connections. This permits fake capture sources and deterministic inference fixtures in automated tests.

## Capture design: Windows WASAPI loopback and microphone

### Device management

An audio-device adapter enumerates WASAPI output endpoints and microphone inputs, identifies defaults, and returns stable-enough runtime identifiers plus human-readable names. The selected output endpoint is mapped to its loopback capture endpoint through PyAudioWPatch.

MVP capture is output-device loopback, not guaranteed per-process capture. Windows application-loopback APIs or a small C# helper remain alternatives only if future scope requires per-application audio or if PyAudioWPatch proves unreliable.

M0 validates only that the selected/default output and its loopback endpoint can be enumerated and recorded, alongside the reference microphone. Production default mapping, endpoint identity, device removal/reconnection, and notification behavior belong to M2; the broad Bluetooth and device/application matrix belongs to M6. The production UI must not silently switch endpoints during a recording; it records the chosen endpoint identity and reports loss/change.

### Separate pipelines

There are two recorder instances with no shared audio buffer:

```text
WASAPI loopback callback/read -> system bounded queue -> system WAV writer
Microphone callback/read      -> microphone bounded queue -> microphone WAV writer
```

Each pipeline owns:

- Its device stream, native format metadata, bounded buffer, writer, counters, levels, and error state.
- Its own raw PCM WAV file and channel metadata.
- Sample/frame counts, discontinuity/overflow counters, and timing anchors.
- A stop handshake that drains already accepted blocks and finalizes the file.

The two pipelines begin from one application-level start command but hardware streams may open at slightly different instants. Start offsets must therefore be recorded, not assumed to be zero. Files may have different native sample rates or channel counts. Raw files remain unchanged; a derived transcription input may be resampled/downmixed to the format required by faster-whisper.

Queues are bounded so an unhealthy disk cannot cause unbounded memory growth. An overflow is a visible data-integrity error with a counter, not a silently dropped block. M0 needs only enough received/written/missing-block accounting to evaluate its 10-minute reference run. Production block sizes, queue capacity, flush interval, backpressure behavior, pressure/failure tests, and WAV finalization strategy are designed and validated in M2, then stressed across the broader M6 matrix.

### Recording state machine

The application-level state machine is authoritative:

```text
draft -> preparing -> recording <-> paused -> finalizing -> recorded
                                              |             |
                                              v             v
                                            failed       processing
                                                              |
                                             cancelled/failed/completed
```

Invalid transitions are rejected. Pause/resume applies to all active channels as one coordinated command. Each channel records its acknowledgement time and active recording spans. Whether pauses create silence in a continuous file or create a compact file plus explicit span mapping is an M2 production decision; either representation must preserve the same session timeline and be crash-recoverable. M0 does not need pause/resume support.

## Local faster-whisper transcription

After recording is finalized, the job runner processes each active raw file independently:

1. Validate and fingerprint the raw WAV without modifying it.
2. Create a disposable/replaceable normalized derivative if format conversion is needed.
3. Load the requested local faster-whisper model and record exact model/settings/runtime metadata.
4. Pass the explicit channel language (`en` or `tr`) and optional initial prompt/technical terms.
5. Stream raw segments to a new result file using crash-safe checkpoints.
6. Validate segment ordering/ranges and atomically mark that channel result complete.
7. Map segments to the session timeline and merge only after all requested channels have a terminal result.

`large-v3` is the accuracy candidate and `turbo` the speed candidate. Neither is declared the universal default until M0 compares WER, real-time factor, VRAM, RAM, and operational reliability on representative English and Turkish samples. VAD, beam size, compute type, and prompting are versioned inference settings; tuning must not overwrite previous raw output.

For GPU memory predictability, channels are transcribed sequentially by default. Parallel channel inference is not needed for the MVP and would require measurements before adoption.

## English and Turkish handling

- Presets populate, but do not hide, per-channel language selections.
- The ISO-like internal values are `en` and `tr`; display labels may be localized independently.
- Each value is passed explicitly to faster-whisper. Automatic detection may be recorded during experiments but must not silently override user intent.
- No translation task is invoked. Output remains in the source/channel language.
- Storage, merge, editor, TXT, JSON, and DOCX paths use Unicode and are tested with Turkish characters (`ç, ğ, ı, İ, ö, ş, ü`).
- Mixed-language speech inside a single channel is not a separately guaranteed MVP capability. The custom preset supports different languages across channels.

## Internal timestamp and merge strategy

Wall-clock time can jump and is not suitable for audio ordering. Every session receives:

- A UUID.
- A UTC wall-clock creation time for display/audit.
- A process-local monotonic origin for ordering during capture.
- Per-channel stream-open/start monotonic anchors.
- Per-block first-sample frame index and, when available, host/ADC timing metadata.
- Pause/resume spans and discontinuity markers.

Whisper segment times are offsets within the normalized channel audio. A timeline mapper converts each offset through the derivative-to-raw sample mapping and active recording spans to `session_offset_ns` (or integer microseconds). Integers are stored to avoid repeated floating-point comparison ambiguity.

Merged ordering uses a stable key such as:

```text
(session_start_offset, session_end_offset, source_priority, source_segment_index)
```

`source_priority` is only a deterministic tie-breaker and does not claim conversational ordering for overlapping speech. Overlap is preserved as two independently labeled blocks. Adjacent same-source segments may be grouped for display under documented gap/punctuation rules, while raw segment boundaries and timestamps stay intact.

For M0, the CLI records simple per-channel capture start references and uses faster-whisper's internal segment offsets to demonstrate a chronological labeled TXT merge. Detailed initial-offset analysis, independent-device clock drift, pause/resume span mapping, and production timestamp tolerances belong to M2; M6 repeats the resulting design over long and varied sessions. If host timestamps and sample-count mapping are inadequate, alternatives include periodic calibration, corrective resampling of a derivative, or a native WASAPI helper. Raw recordings are never time-stretched in place.

## Session storage and crash recovery

### Storage model

Each session has a user-local directory, outside the repository:

```text
sessions/<session-id>/
├── session.json
├── capture/
│   ├── system_raw.wav
│   └── microphone_raw.wav       # only when enabled
├── transcription/
│   └── <run-id>/
│       ├── run.json
│       ├── system_segments.json
│       └── microphone_segments.json
├── transcript/
│   ├── merged_raw.json
│   └── edited.json
└── exports/                     # optional user-selected/session-local copies
```

`session.json` is the per-session recovery authority. It contains a schema version, session/configuration metadata, state, active channels, file metadata, counters, timeline anchors/spans, known errors, and references to immutable transcription runs. Changes use write-new, flush, and atomic-replace semantics where Windows permits.

SQLite is a convenience index for recent-session queries, not a second authority for capture recovery. It stores denormalized session summaries and can be rebuilt from manifests. This resolves the plan's potential JSON/SQLite dual-source inconsistency.

### Durability and recovery

- Raw data and raw segments are append/checkpoint-oriented; edited output uses versioned or atomic replacement writes.
- Writers flush at a measured interval and update durable progress in the manifest without claiming bytes that have not been flushed.
- On startup, nonterminal sessions are scanned. File headers, sizes, frame counts, checksums/fingerprints where useful, and manifest checkpoints are reconciled.
- Standard WAV headers may be stale after process termination. M2 must select and validate a repairable writing strategy: periodically checkpointing headers, recording sidecar frame metadata, chunking capture into independently valid WAV parts and joining only as a derivative, or another tested approach. M0 validates normally finalized WAV outputs only.
- Recovery never overwrites the original partial artifact. Repaired or consolidated files are new derivatives until explicitly adopted.
- Raw audio and raw model segments are retained unless the user selects and confirms their deletion. Cleanup policies may target regenerable temporary normalized audio, never raw assets by default.

## Thread and process boundaries

| Boundary | Responsibility | Communication |
| --- | --- | --- |
| Qt main thread | Widgets, navigation, lightweight validation, presentation state | Qt signals/slots and immutable status messages |
| System capture worker | Loopback read/callback, counters, level calculation, system writer | Bounded commands/events; never touches widgets |
| Microphone capture worker | Microphone read/callback, counters, level calculation, microphone writer | Bounded commands/events; absent when mic disabled |
| Persistence service | Atomic manifests, index updates, recovery scan | Serialized application commands |
| Transcription worker process | Model load, conversion orchestration, local inference, segment checkpoints | Explicit job/result/progress protocol with cancellation |

Capture workers are threads because they coordinate with native real-time-ish I/O and stream ownership; M0 may use whichever simple callback or blocking-read approach proves basic capture feasibility, while M2 selects and validates the production worker design. Transcription uses a separate spawned process to isolate CTranslate2/CUDA memory and crashes from the GUI and to make cancellation/cleanup tractable. Windows uses spawn semantics, so all process messages must be serializable and application startup must be guarded correctly.

Production transcription process isolation, progress, cancellation, crash behavior, and GPU cleanup are implemented and validated in M3. Frozen-executable interaction is validated in M7. If process startup or packaging is unreliable, the documented alternative is a dedicated `QThread`/worker with strict lifecycle management; adopting it requires a recorded technical decision but does not change product scope.

## Error handling and observability

Errors are typed by subsystem and carry a user-safe message, technical cause, affected channel/job, retryability, and preservation/recovery status.

- **Configuration:** unsupported OS, invalid path, unavailable device, model absent.
- **Capture:** open failure, discontinuity/overflow, silence, device loss, disk pressure/write failure.
- **Inference:** download/load failure, incompatible CUDA/runtime, out-of-memory, corrupt audio, cancellation.
- **Persistence/export:** malformed manifest, recovery mismatch, permission failure, disk-full, DOCX/TXT write failure.

Rules:

- Never convert a channel failure into silent success.
- Preserve already durable data before moving a session to `failed`.
- Retry only idempotent operations and never overwrite an earlier raw transcription run.
- Surface a concrete next action: choose device/path, free space, retry CPU, reacquire model, open recovered session, or export elsewhere.
- Cancellation is a normal terminal job outcome; it does not delete inputs or prior results.
- Logs use rotating local files and exclude transcript/audio content, prompts, and session titles by default. Sensitive diagnostic export, if ever added, requires explicit review and user action.

## GPU and CPU fallback

At job start, a capability probe records OS, relevant runtime/library versions, detected compute device, usable compute types, and available memory where reliable. The selection policy is:

1. Attempt the user-selected/validated GPU configuration.
2. If GPU is absent or initialization fails, retain the diagnostic and offer/perform the documented CPU fallback with clear status.
3. If GPU runs out of memory, unload the model and either retry a validated lower-memory compute configuration or fall back to CPU; no silent model switch is allowed.
4. Record actual device, model, compute type, and versions in the run metadata.

M0 validates faster-whisper/CTranslate2 CUDA and cuDNN feasibility on the target RTX 5070 Ti, records RAM/VRAM/runtime for `large-v3` and `turbo`, and requires at least one model to complete on that GPU. A very short CPU import or transcription smoke check is optional and non-blocking in M0. Production CPU fallback selection, failure behavior, user messaging, performance characterization, and practical model/settings are implemented and validated in M3. CPU fallback is a reliability path, not a promise of real-time or fast processing.

## Packaging approach

The planned packager is `pyside6-deploy`, producing a Windows application that includes Python and application dependencies but excludes model weights. First use downloads the chosen model into a documented user cache with progress, verification, resumable/retry behavior where supported, and disk-space checks.

Packaging must account for:

- PySide6/Qt plugins and Windows assets.
- PyAudioWPatch/PortAudio native components.
- faster-whisper, CTranslate2, FFmpeg/runtime needs, CUDA/cuDNN DLL discovery, and CPU-only behavior.
- Multiprocessing spawn from a frozen executable.
- Writable data/model/log directories outside the installation directory.
- Licenses/notices for bundled components and downloaded models.
- Optional code signing and installer technology, which are release decisions rather than assumed capabilities.

These native components are a known integration risk, but packaging is not part of the small CLI feasibility prototype. M7 begins with a minimal frozen-build smoke experiment covering import/startup, device enumeration, worker-process startup, and model runtime, then owns the production installer, first-use download UX, and clean-machine release validation.

## Technical risks, validation, and alternatives

| Risk or unresolved choice | Validation milestone and evidence | Preferred direction | Alternative if evidence fails |
| --- | --- | --- | --- |
| PyAudioWPatch loopback enumeration/capture varies by endpoint | **M0:** selected/default endpoint enumeration and 10-minute reference capture; **M6:** broad endpoint matrix | PyAudioWPatch WASAPI loopback adapter | Native WASAPI/C# capture helper behind the same port |
| Two independent clocks start apart or drift | **M2:** initial skew, drift, and production timeline mapping; **M6:** long-session validation | Monotonic anchors + sample counts + span mapping | Periodic calibration/corrected derivative or native shared-clock capture |
| Pause semantics can break merge timing | **M2:** coordinated pause/resume and active-span tests | Explicit session spans mapped from sample offsets | Valid silence insertion with documented markers |
| WAV header is invalid after a crash | **M2:** forced termination and repairable/checkpointed/chunked strategy | Checkpointed header plus sidecar metadata if proven safe | Independently valid chunk files consolidated later |
| Callback queues overflow during disk/CPU pressure | **M2:** bounded-queue and fault tests; **M6:** scenario stress | Small blocks, dedicated writers, observable counters | Blocking read/adjusted buffers or chunk writer design |
| `large-v3`/`turbo` support and quality differ by runtime | **M0:** same permissioned EN/TR samples with WER, runtime, RAM/VRAM; **M6:** comprehensive baseline | Keep both modes with evidence-based default | Retain supported model(s); record any scope decision for user approval |
| RTX 5070 Ti CUDA/CTranslate2 compatibility | **M0:** at least one successful GPU model and comparison measurements | Documented compatible runtime matrix | M3 production CPU fallback while GPU dependency strategy is corrected |
| CPU fallback may be impractically slow | **M3:** end-to-end fallback behavior and performance; optional non-blocking M0 smoke | Clear fallback status and measured configuration | Offer a validated smaller/lower-compute setting only with explicit scope approval |
| Worker process and frozen app conflict | **M3:** production process isolation; **M7:** frozen-build interaction | Separate transcription process | Managed worker thread if isolation cannot be packaged reliably |
| `pyside6-deploy` misses native dependencies | **M7:** minimal frozen-build smoke and clean-machine packaging tests | Continue with pyside6-deploy | Evaluate PyInstaller or Nuitka in a recorded architecture decision |
| Model download is large/interrupted | **M7:** cache/download interruption and retry integrity | External verified first-use download | Dedicated downloader/cache manager |
| Bluetooth or device switching causes format/loss issues | **M6:** application/device matrix and disconnect scenarios | Fail visibly and preserve prior blocks | Reconnect as a new capture span/file only after explicit design/test |
| Microphone captures speaker output acoustically | **M6:** speaker/microphone scenario | Recommend headphones and warn | Echo cancellation remains out of MVP scope |

M0 results should be recorded in a short feasibility report with hardware, Windows build, selected devices, library/runtime versions, commands/settings, capture counters, model measurements, artifacts, failures, unresolved risks, and deferred milestone ownership. It need not resolve production drift, pause, crash recovery, fault hardening, worker isolation, CPU fallback, packaging, or broad device coverage. No experiment may upload private recordings or commit session/model data.
