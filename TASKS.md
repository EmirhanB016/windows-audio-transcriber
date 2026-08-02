# Implementation Plan

## How to use this file

This checklist translates milestones M0–M7 from [`docs/PROJECT_PLAN.md`](docs/PROJECT_PLAN.md) into implementation work. Product requirements are in [`docs/PRD.md`](docs/PRD.md), and technical boundaries are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

Rules:

- Work on exactly one milestone at a time, in sequence.
- A milestone begins only after its listed dependencies and the preceding milestone's exit gate are satisfied.
- Do not mark a task complete without the associated verification evidence.
- Keep private recordings, user transcripts, model weights/caches, local sessions, and benchmark outputs containing private data outside Git.
- M0 decisions may refine technical implementation, but any product-scope change requires explicit user approval and matching documentation updates.
- All implementation tasks below are intentionally unchecked.

## Milestone sequence and dependencies

| Milestone | Outcome | Depends on |
| --- | --- | --- |
| **M0 — first implementation milestone** | CLI feasibility evidence for loopback/dual capture, local inference, model comparison, and simple labeled merge | Planning documents approved; permissioned test inputs and target Windows hardware available |
| M1 | Project skeleton and basic PySide6 setup UI | M0 exit gate passed and M0 decisions recorded |
| M2 | Reliable, recoverable dual-channel recorder | M1; M0 capture feasibility findings |
| M3 | Local transcription engine with GPU/CPU paths | M2 finalized WAV/session contracts; M0 inference feasibility findings |
| M4 | Deterministic merge and persistent editor | M3 raw segment schema and M2 timeline contract |
| M5 | Export and session management | M4 transcript model; M2/M3 retention and reprocessing contracts |
| M6 | Accuracy baseline and robustness hardening | Complete M1–M5 workflow |
| M7 | Standalone package and initial GitHub release | M6 quality gate and documented limitations |

# M0 — Technical feasibility prototype (FIRST IMPLEMENTATION MILESTONE)

**Goal:** In 2–4 working days, answer the essential capture/transcription feasibility questions with a small command-line prototype before any GUI, production hardening, worker-process architecture, session-history, DOCX, or packaging work.

**Dependencies:** The planning documents in this repository; a Windows 10/11 test machine; access to the target RTX 5070 Ti described in the project plan; at least one permissioned English sample and one permissioned Turkish sample with verified reference text; a system output device and microphone.

## M0 tasks

- [ ] **M0.1 — Record the reference setup.** Note the Windows build, CPU/GPU/RAM, GPU driver, selected output and microphone devices, runtime/library versions, and provenance of permissioned English/Turkish samples. Depends on: permissioned inputs and hardware access.
- [x] **M0.2 — Enumerate the selected loopback device.** List WASAPI output endpoints and identify the loopback endpoint corresponding to the selected/default output; list the microphone needed for the reference run. Broad device-change and endpoint-matrix work is deferred. Depends on: M0.1. Verified 2026-08-02 on Windows build 10.0.26200: default HyperX Cloud III loopback and microphone plus additional endpoints enumerated; see `docs/M0_FEASIBILITY_REPORT.md`. Full M0.1 sample provenance/runtime setup remains open.
- [ ] **M0.3 — Record separate channels concurrently.** Use the CLI prototype to record system output and microphone at the same time for 10 minutes into independent PCM WAV files while counting received/written blocks and any detected missing/overflowed blocks. Depends on: M0.2.
- [ ] **M0.4 — Validate the WAV outputs.** Open both files and check PCM format, headers, channel/sample-rate metadata, frame-derived duration, readable audio, and distinct system/microphone assets. Depends on: M0.3.
- [ ] **M0.5 — Transcribe permissioned English and Turkish samples locally.** Use faster-whisper after recording has ended, pass the explicit source language, and retain raw segment text/timing needed by the prototype. Depends on: M0.4. On 2026-08-02, a real dual-channel Turkish `turbo`/CUDA retry completed with explicit `tr`; permission/provenance evidence and the required English run remain open.
- [ ] **M0.6 — Compare `large-v3` and `turbo`.** Run both on the same verified English and Turkish references; record WER, runtime, peak RAM, peak VRAM, hardware, and inference settings without making an accuracy guarantee. Depends on: M0.5.
- [x] **M0.7 — Confirm target-GPU feasibility.** Complete at least one model successfully on the RTX 5070 Ti and record the working faster-whisper/CTranslate2/CUDA/cuDNN/driver configuration. Depends on: M0.5. Verified 2026-08-02: both channels of a real 60-second Turkish session completed with `turbo`, CUDA float16, faster-whisper 1.2.1, CTranslate2 4.8.1, CUDA 12.8 cuBLAS, cuDNN 9.10.2, and NVIDIA driver 610.74; see `docs/M0_FEASIBILITY_REPORT.md`.
- [ ] **M0.8 — Produce a simple labeled merge.** Use the two channels' internal segment timing and their CLI capture start references to sort segments chronologically and write a `Sistem`/`Ben` TXT output without user-visible timestamps. Detailed clock drift and production pause mapping are deferred. Depends on: M0.3 and M0.5.
- [ ] **M0.9 — Publish a short feasibility report.** Record results, artifact locations, privacy handling, unresolved risks, and any blocker requiring a later technical decision. Do not start M1 until the compact M0 exit gate passes. Depends on: M0.2–M0.8.

An optional short CPU import or single-sample smoke check may be recorded if it is trivial during M0. Failure or omission of that optional check does not block M0; production CPU fallback belongs to M3.

## M0 required tests

- [x] CLI enumeration check identifies the selected/default output's WASAPI loopback endpoint and reference microphone. Verified 2026-08-02 with PyAudioWPatch 0.2.12.8; device evidence is recorded in `docs/M0_FEASIBILITY_REPORT.md`.
- [ ] Manual 10-minute simultaneous loopback/microphone run produces separate PCM WAV files and reports zero detected missing blocks in the reference setup.
- [ ] WAV validation opens both files and verifies format metadata, frame-derived duration, readable content, and separate identities.
- [ ] Permissioned English and Turkish samples complete local faster-whisper transcription with explicit languages.
- [ ] `large-v3` and `turbo` comparison records WER, runtime, peak RAM, and peak VRAM on the same verified samples.
- [x] At least one GPU run completes on the RTX 5070 Ti with its working runtime versions recorded. Verified 2026-08-02 with real dual-channel `turbo` CUDA float16 inference; both system and microphone segment results completed.
- [ ] Merge smoke check produces chronologically ordered, labeled TXT output using internal segment timing.
- [x] Privacy check confirms no private audio/transcript/model/session artifact is staged in Git and no session content is uploaded. Verified against the synthetic-only automated run and Git index on 2026-08-02; `.gitignore` covers local recordings, sessions, transcripts, benchmarks, and model caches.

## M0 acceptance criteria / exit gate

- [ ] The selected/default Windows output's WASAPI loopback endpoint can be enumerated and recorded.
- [ ] System output and microphone can be captured concurrently for 10 minutes into separate PCM WAV files with zero detected missing blocks in the reference setup.
- [ ] Both WAV files open successfully and pass the documented PCM/header/metadata/frame-duration checks.
- [ ] Permissioned English and Turkish samples are transcribed locally with faster-whisper using explicit languages.
- [ ] `large-v3` and `turbo` results include WER, runtime, RAM, and VRAM measured on the same verified samples.
- [x] At least one proposed model completes successfully on the target RTX 5070 Ti with the working runtime configuration recorded. Verified 2026-08-02 with `turbo` CUDA float16 on both channels of a real Turkish session.
- [ ] The CLI prototype merges both channels chronologically into labeled TXT using internal segment timing.
- [ ] A short feasibility report records the results, limitations, unresolved risks, and deferred engineering work.
- [ ] No GUI, production packaging, exhaustive crash recovery, production worker isolation, or full failure-hardening work is required to pass M0.

# M1 — Project skeleton and basic UI

**Goal:** Establish tested repository layers and a responsive PySide6 shell for session configuration.

**Dependencies:** M0 exit gate and feasibility report.

## M1 tasks

- [ ] **M1.1 — Establish project tooling and layout.** Add the approved package structure, dependency metadata/lock strategy, test layout, formatting/lint/type/test commands, and Windows developer setup instructions. Depends on: M0.9.
- [ ] **M1.2 — Define domain contracts.** Implement typed configuration, channel/device descriptors, preset mappings, session states, and validation without Qt or hardware dependencies. Depends on: M1.1.
- [ ] **M1.3 — Create the PySide6 application shell.** Add startup/shutdown handling, main window, navigation, and an error boundary; keep blocking work outside the main thread. Depends on: M1.1.
- [ ] **M1.4 — Build the home screen.** Provide `Yeni Kayıt`, empty/recent-session placeholders, and recoverable-session entry points without implementing history yet. Depends on: M1.3.
- [ ] **M1.5 — Build new-session setup.** Add title, preset, output device, system language, microphone toggle/device/language, storage location, and consent acknowledgement. Depends on: M1.2–M1.3.
- [ ] **M1.6 — Implement presets.** Map `İngilizce Ders`, `Türkçe Toplantı`, and `Özel` exactly as specified while preserving editable custom choices. Depends on: M1.2 and M1.5.
- [ ] **M1.7 — Integrate read-only device enumeration.** Show friendly output/microphone names, defaults, refresh, and unavailable-device states using the M0 adapter decision. Depends on: M1.5.
- [ ] **M1.8 — Persist non-sensitive preferences locally.** Save and reload appropriate UI preferences; do not treat local preferences as session truth or store recording content in Git. Depends on: M1.2 and M1.5.
- [ ] **M1.9 — Document M1 verification and limitations.** Record tested Windows builds/devices and any deviations. Depends on: M1.1–M1.8.

## M1 required tests

- [ ] Unit tests cover preset-to-language/microphone mapping and custom settings.
- [ ] Unit tests cover valid/invalid configuration and session-state transitions introduced in M1.
- [ ] Unit tests cover preference round-trip and corrupt/missing preference recovery.
- [ ] UI tests cover preset switching, microphone enablement, validation, consent acknowledgement, and Unicode Turkish labels.
- [ ] Adapter tests use fake device inventories for defaults, duplicates, missing devices, and refresh.
- [ ] Manual Windows test confirms startup/shutdown and correct device lists without UI freezes.

## M1 acceptance criteria / exit gate

- [ ] The app opens and closes cleanly on a supported Windows test machine.
- [ ] The user can select each preset and create a valid configuration with correct per-channel language defaults.
- [ ] Output and microphone devices are listed correctly and unavailable/default changes are clearly represented.
- [ ] Recording cannot start from setup without required configuration and consent acknowledgement.
- [ ] Automated M1 tests and documented manual checks pass.

# M2 — Reliable audio recording engine

**Goal:** Deliver durable, observable dual-channel recording and recovery, building on the basic capture feasibility established in M0.

**Dependencies:** M1 exit gate; M0 capture feasibility findings.

## M2 tasks

- [ ] **M2.1 — Implement session creation and manifest schema.** Use versioned, atomic durable metadata with explicit channel/timeline/file/counter states. Depends on: M1.2 and M0.9.
- [ ] **M2.2 — Implement the system capture worker.** Own loopback stream, bounded buffering, incremental writer, sample/timing counters, levels, and terminal handshake. Depends on: M2.1.
- [ ] **M2.3 — Implement the microphone capture worker.** Use the same contract but a fully independent stream/file/buffer; do not start when disabled. Depends on: M2.1.
- [ ] **M2.4 — Implement coordinated recording state transitions and timeline mapping.** Prepare/start/pause/resume/finalize both channels, persist acknowledgements and active spans, analyze initial clock offset/drift, and define the production mapping from channel sample positions to the shared session timeline. Depends on: M2.2–M2.3.
- [ ] **M2.5 — Add recording UI status.** Display elapsed time, active channel levels/status, pause/resume/finish controls, disk space, and obvious recording state; do not show live text. Depends on: M2.4.
- [ ] **M2.6 — Detect capture integrity problems.** Track discontinuities/overflows, silence/no source, queue pressure, device loss, write errors, and disk thresholds per channel. Define observable behavior without silently dropping data. Depends on: M2.2–M2.4.
- [ ] **M2.7 — Design and implement safe finalization.** Select and verify the production repairable/checkpointed/chunked WAV strategy, drain accepted blocks, finalize/validate each file, reconcile manifest counters, and expose partial-channel results. Depends on: M2.2–M2.6.
- [ ] **M2.8 — Implement startup and crash recovery.** Find nonterminal sessions, validate/checkpoint or reconstruct assets using the M2 durability design, preserve originals, quantify the unflushed window, and present recoverable status. Depends on: M2.1 and M2.7.
- [ ] **M2.9 — Add privacy-safe capture diagnostics.** Rotate local logs and record event/counter metadata without audio samples, transcript content, or titles by default. Depends on: M2.6.
- [ ] **M2.10 — Document reference hardware and timing results.** Record initial offset, clock drift, pause/resume mapping, 60-minute capture behavior, failure behavior, and known endpoint limitations. The broad 120-minute/device/application matrix remains M6. Depends on: M2.2–M2.9.

## M2 required tests

- [ ] Unit tests cover every valid/invalid recording state transition, coordinated channel acknowledgements, pause/resume spans, and production timeline mapping.
- [ ] Unit tests cover manifest schema, atomic update, corrupt/stale state, index-free recovery, and schema-version handling.
- [ ] Integration tests use fake sources to verify separate WAV output, frame counts, initial offset/drift handling, pause/resume mapping, bounded buffers, finalization, and a disabled microphone.
- [ ] Fault-injection tests cover channel open failure, writer/disk failure, queue pressure/buffer overflow, device loss, disk warning, and process termination at recovery checkpoints.
- [ ] UI tests verify controls/status and ensure one-channel failure is attributed and understandable.
- [ ] Manual 60-minute reference recording reports zero detected lost blocks.
- [ ] Manual forced-crash recovery validates the selected repairable/checkpointed/chunked strategy and preserves all blocks before the measured durability boundary.
- [ ] Manual reference-device checks cover system output and microphone on/off; the broad application, Bluetooth, and device-change matrix is required in M6.

## M2 acceptance criteria / exit gate

- [ ] A 60-minute system-plus-microphone recording completes with zero detected lost blocks in the defined reference setup.
- [ ] Raw channels remain independent and their timeline mapping is sufficient for deterministic later merge.
- [ ] Pause/resume, finish, and partial-channel failure leave valid and accurately described artifacts.
- [ ] A device/write/disk/capture failure is visible, channel-specific, and does not erase completed data.
- [ ] Forced termination followed by startup recovery retains completed blocks as defined by the M2 durability contract.
- [ ] All M2 automated and required manual tests pass with evidence.

# M3 — Local transcription engine

**Goal:** Produce versioned raw English/Turkish segments locally without freezing the UI.

**Dependencies:** M2 exit gate and finalized raw-audio/session schema; M0 model/runtime feasibility findings.

## M3 tasks

- [ ] **M3.1 — Define transcription run schema.** Version model identity, device/compute type, language, prompt/settings, input fingerprint, status, progress, and output paths. Depends on: M2.1 and M0.9.
- [ ] **M3.2 — Implement model/cache manager.** Discover verified local models, report requirements, and expose download hooks without bundling weights. Full first-use UX remains M7. Depends on: M3.1.
- [ ] **M3.3 — Implement immutable input validation and normalization.** Validate raw WAV and create regenerable model-input derivatives without modifying raw capture. Depends on: M2.7 and M3.1.
- [ ] **M3.4 — Implement faster-whisper adapter.** Support `large-v3`, `turbo`, explicit `en`/`tr`, documented beam/VAD/compute settings, and optional initial prompt. Depends on: M3.2–M3.3.
- [ ] **M3.5 — Implement and comprehensively validate GPU selection and CPU fallback.** Probe capability, establish production CPU behavior, record actual runtime, handle unavailable GPU/initialization/OOM failures, and communicate any fallback or model/compute change explicitly. Depends on: M3.4.
- [ ] **M3.6 — Implement versioned segment checkpoints.** Store raw text/timestamps and settings in a new run, validate monotonic ranges, and finalize atomically. Depends on: M3.1 and M3.4.
- [ ] **M3.7 — Implement and validate production worker-process isolation.** Use a spawned Windows job runner, process channels sequentially by default, report progress, support cancellation/retry, isolate crashes, clean up GPU resources, and leave the UI responsive. Depends on: M3.4–M3.6.
- [ ] **M3.8 — Add processing UI.** Show model, actual device, active channel, progress, cancel, retry, and actionable errors. Depends on: M3.7.
- [ ] **M3.9 — Implement reprocessing.** Start a new run with different supported settings while preserving raw audio and previous raw run output. Depends on: M3.6–M3.8.
- [ ] **M3.10 — Document tested runtime matrix.** Record GPU/CPU versions, models, compute types, memory/time results, and limitations without accuracy claims beyond measured data. Depends on: M3.4–M3.9.

## M3 required tests

- [ ] Unit tests cover language/model/settings mapping, run IDs, input fingerprints, segment validation, and status transitions.
- [ ] Integration tests with a fake inference adapter cover spawned worker lifecycle, per-channel isolation, progress, cancellation, retry, worker crash, GPU-resource cleanup signaling, and prior-run preservation.
- [ ] Integration test confirms raw WAV remains byte-identical after normalization/transcription.
- [ ] GPU-unavailable and GPU-initialization-failure tests verify explicit CPU fallback behavior.
- [ ] Manual GPU runs transcribe permissioned English and Turkish samples with the recorded target configuration.
- [ ] Manual CPU runs transcribe permissioned English and Turkish smoke samples.
- [ ] UI responsiveness test verifies recording is not active during inference and normal UI interactions continue.

## M3 acceptance criteria / exit gate

- [ ] Each active channel is transcribed locally in its explicitly selected English or Turkish language.
- [ ] Raw segment JSON is complete, versioned, internally timestamped, and linked to exact inputs/settings.
- [ ] GPU operation and CPU fallback both behave as documented; fallback is never silent.
- [ ] Cancellation/failure preserves raw audio and all previously completed raw runs.
- [ ] A session can be reprocessed with another supported model/configuration without overwriting prior evidence.
- [ ] The Qt UI remains responsive and all M3 tests pass.

# M4 — Merge and transcript editor

**Goal:** Deterministically combine raw channel segments and persist a separate user-edited transcript.

**Dependencies:** M3 exit gate/raw segment schema; M2 session timeline and active-span mapping.

## M4 tasks

- [ ] **M4.1 — Implement timeline mapping.** Convert channel-relative segment offsets through normalization/sample/span metadata to integer session offsets. Depends on: M2.4, M3.3, and M3.6.
- [ ] **M4.2 — Implement stable merge.** Sort with a documented tie-breaker, retain overlaps, and attach source identity without inferring remote speakers. Depends on: M4.1.
- [ ] **M4.3 — Implement presentation grouping.** Group compatible adjacent same-source segments into readable paragraphs while retaining raw segment boundaries/text. Depends on: M4.2.
- [ ] **M4.4 — Implement source layouts.** Use `Sistem`/`Ben` for dual-channel sessions and plain text for system-only lessons; hide timestamps from the MVP view. Depends on: M4.3.
- [ ] **M4.5 — Define raw versus edited transcript storage.** Create an immutable merged-raw representation and a separately persisted edited document with provenance/version metadata. Depends on: M4.2.
- [ ] **M4.6 — Build transcript editor.** Provide Unicode editing, find/replace, save, unsaved-change handling, and reopen. Do not add generative correction or summary features. Depends on: M4.4–M4.5.
- [ ] **M4.7 — Handle stale edits and reprocessing.** Keep old edits linked to their source run and ask the user how to create/rebase a view when a new raw run exists; never silently replace text. Depends on: M3.9 and M4.5.

## M4 required tests

- [ ] Unit tests cover offsets, unequal starts, sample-rate conversion mapping, pause spans, drift-correction metadata if adopted, invalid ranges, and integer rounding boundaries.
- [ ] Unit tests cover stable sort, exact ties, overlaps, empty channels, adjacent grouping, and label assignment.
- [ ] Unit tests prove presentation grouping leaves raw segment text/timestamps unchanged.
- [ ] Persistence tests cover raw/edited separation, Unicode Turkish/English round-trip, atomic save, crash during save, and reopen.
- [ ] UI tests cover system-only/dual-channel layouts, hidden timestamps, edit/save, find/replace, and unsaved changes.
- [ ] Manual review compares merged output to the M0 merge fixture and a real permissioned dual-channel sample.

## M4 acceptance criteria / exit gate

- [ ] System and microphone segments appear in deterministic chronological order with correct source attribution.
- [ ] Overlapping speech remains represented without a false speaker-order claim.
- [ ] Timestamps remain stored internally but are absent from the default transcript view.
- [ ] Users can edit, find/replace, save, close, and reopen without changing the raw transcript.
- [ ] System-only sessions render as readable plain text.
- [ ] All M4 automated and manual comparison tests pass.

# M5 — Export and session management

**Goal:** Complete the local user workflow for reopening, exporting, retaining, deleting, and reprocessing sessions.

**Dependencies:** M4 exit gate; M2 manifest/recovery and M3 run-version contracts.

## M5 tasks

- [ ] **M5.1 — Implement rebuildable session index.** Populate SQLite from manifest summaries, support recent/history queries, and rebuild after missing/corrupt index. Depends on: M2.1 and M4.5.
- [ ] **M5.2 — Build session history UI.** List status/title/date/duration without loading transcript content unnecessarily; open completed, failed, or recoverable sessions. Depends on: M5.1.
- [ ] **M5.3 — Implement TXT exporter.** Export the edited/current presentation with Unicode, paragraphs, and correct label layout; do not include timestamps by default. Depends on: M4.4–M4.6.
- [ ] **M5.4 — Implement DOCX exporter/template.** Produce editable, conservative Word formatting with title metadata, source labels, and paragraphs; keep raw content unchanged. Depends on: M4.4–M4.6.
- [ ] **M5.5 — Add export UX.** Choose destination, handle collisions explicitly, report permission/disk failures, and never delete session data after export. Depends on: M5.3–M5.4.
- [ ] **M5.6 — Complete reprocessing UX.** Select supported model/settings and preserve/run-link all prior raw and edited versions. Depends on: M3.9 and M4.7.
- [ ] **M5.7 — Implement targeted raw-data deletion.** Enumerate exact raw audio/raw transcript targets, explain consequences, require explicit confirmation, update manifest/index, and report partial failures. Depends on: M5.1.
- [ ] **M5.8 — Enforce retention defaults.** Verify no workflow, cleanup, export, completion, or cancellation deletes raw audio or raw transcript data automatically. Depends on: M5.6–M5.7.
- [ ] **M5.9 — Document local storage/privacy behavior.** State data/cache/log locations, deletion semantics, backup/synced-folder caveats, and lack of application-level encryption unless later implemented. Depends on: M5.1–M5.8.

## M5 required tests

- [ ] Unit/integration tests cover index build/rebuild, duplicate manifests, moved/missing files, and corrupt index recovery.
- [ ] TXT golden tests cover English/Turkish Unicode, dual-channel labels, system-only layout, paragraphs, and no default timestamps.
- [ ] DOCX structural tests cover paragraphs/styles/text order/source labels and Unicode.
- [ ] Manual DOCX checks pass in documented Microsoft Word and Google Docs import versions.
- [ ] Export fault tests cover existing destination, permissions, disk-full simulation where safe, and retry without session loss.
- [ ] Reprocessing tests prove previous raw runs and edited versions remain present.
- [ ] Deletion tests prove no delete occurs without confirmation, cancellation is safe, only selected paths are targeted, partial failure is reported, and index/manifest remain consistent.
- [ ] Retention regression test inventories raw assets before and after save/export/reprocess/cancel/close.

## M5 acceptance criteria / exit gate

- [ ] Session history can be rebuilt from manifests and opens completed/recoverable sessions accurately.
- [ ] TXT and DOCX preserve text order, Unicode, paragraph structure, and required labels without visible timestamps by default.
- [ ] DOCX opens correctly in the documented Word and Google Docs tests.
- [ ] Reprocessing and export never destroy raw audio, raw segments, prior runs, or edits.
- [ ] Raw data deletion occurs only after explicit targeted confirmation and produces an auditable resulting state.
- [ ] All M5 tests pass.

# M6 — Accuracy and robustness

**Goal:** Establish an honest quality baseline and harden the complete workflow across realistic Windows/audio conditions.

**Dependencies:** M1–M5 exit gates; permissioned representative evaluation data.

## M6 tasks

- [ ] **M6.1 — Create the private evaluation manifest.** Catalog three 5–10 minute clean English lesson clips, three 5–10 minute Turkish meeting clips, one Turkish microphone clip, and at least one technical-term-heavy sample with permissions and verified references. Store private assets outside Git. Depends on: authorized inputs.
- [ ] **M6.2 — Add reproducible WER tooling.** Define English/Turkish normalization, exclusions, tool version, and machine-readable output; do not tune on hidden/test references without recording the practice. Depends on: M6.1.
- [ ] **M6.3 — Benchmark model/settings matrix.** Compare `large-v3` and `turbo`, beam/VAD/prompt configurations, GPU/CPU where practical, and record WER, real-time factor, RAM, VRAM, hardware, and versions. Depends on: M6.2.
- [ ] **M6.4 — Establish baseline and regression policy.** Publish measured results and variance/limitations; assess provisional ≤8% English and ≤12% Turkish clean-sample goals without converting them into guarantees. Depends on: M6.3.
- [ ] **M6.5 — Run long-duration capture tests.** Complete documented 60-minute acceptance and 120-minute robustness sessions with counters, drift, disk/resource use, and recovery evidence. Depends on: M2 and M4.
- [ ] **M6.6 — Run the broad application/device/failure scenario matrix.** Exercise silence, queue/disk pressure, Chrome/YouTube, VLC, Teams, Zoom, wired/Bluetooth endpoints, speaker-plus-mic echo, default/device removal/change, and mic disabled. Depends on: M6.5.
- [ ] **M6.7 — Harden errors and logs.** Resolve actionable failures found by the matrix, redact content by default, and document remaining limitations. Depends on: M6.3 and M6.5–M6.6.
- [ ] **M6.8 — Update public documentation.** Add only measured benchmark results with dataset description/provenance constraints, hardware/model/settings, and known limitations. Never publish private content. Depends on: M6.4–M6.7.

## M6 required tests

- [ ] WER unit tests cover normalization, punctuation/case rules, Turkish characters, empty references/hypotheses, and known error counts.
- [ ] Benchmark rerun on identical inputs/settings produces results within documented nondeterminism/tolerance.
- [ ] Regression comparison flags accuracy degradation against the accepted baseline.
- [ ] Manual 60-minute test has zero detected lost blocks; any exception blocks the milestone.
- [ ] Manual 120-minute, Bluetooth, silence, echo, queue-pressure, disk/write-failure, device-removal, Teams, and Zoom tests have recorded outcomes and no silent failure.
- [ ] Recovery tests are repeated after long capture, disk/write failure, and device failure.
- [ ] Offline end-to-end test (after model acquisition) verifies no network is required and session content is not uploaded.
- [ ] Git/privacy audit confirms private evaluation assets, transcripts, session state, and model files are absent from version control.

## M6 acceptance criteria / exit gate

- [ ] A reproducible baseline report exists for representative permissioned English and Turkish data.
- [ ] All public quality statements are measured, scoped, and reproducible; no `near-perfect` or `100% accurate` claim exists.
- [ ] The 60-minute zero-detected-lost-block acceptance test passes on the reference setup.
- [ ] Required hardware/application scenarios have documented results and every known limitation is in the README.
- [ ] No open severity-one data-loss, privacy, or unreported-channel-failure defect remains.
- [ ] All M6 tests and the regression gate pass.

# M7 — Packaging and GitHub release

**Goal:** Deliver a tested standalone Windows package and release documentation without bundling models or user data.

**Dependencies:** M6 exit gate; proposed packaging architecture; resolved release-blocking defects.

## M7 tasks

- [ ] **M7.1 — Validate and finalize the `pyside6-deploy` build.** Begin with a minimal frozen-build smoke covering native imports, device enumeration, worker-process startup, and model runtime; then include Qt, audio, inference, export, process-spawn, and required native runtime assets with reproducible build inputs. Depends on: M6 and M3.7.
- [ ] **M7.2 — Implement first-use model acquisition.** Keep weights out of the package/repository; provide identity/size/disk checks, progress, verification, cancel/retry, partial-download recovery, and cache location. Depends on: M3.2.
- [ ] **M7.3 — Add system capability UX.** Explain actual GPU/CPU selection, compatible runtime state, fallback, and measured performance caveats. Depends on: M3.5 and M6.3.
- [ ] **M7.4 — Choose and build distribution format.** Produce the approved executable/installer, licenses/notices, version metadata, uninstaller behavior, and optional signing decision. Depends on: M7.1–M7.3.
- [ ] **M7.5 — Test clean Windows installation.** Use Windows 10/11 environments without Python, preloaded model caches, or development runtimes; exercise first-use download and core workflow. Depends on: M7.4.
- [ ] **M7.6 — Configure CI.** Run deterministic unit/integration tests with fake audio/inference where hardware is unavailable; build/package checks must not download private data or model weights unexpectedly. Depends on: M7.1.
- [ ] **M7.7 — Complete release documentation.** Update README, setup/troubleshooting, architecture links, privacy/consent warnings, tested systems, benchmark context, limitations, and contribution instructions. Depends on: M7.5–M7.6.
- [ ] **M7.8 — Produce permission-safe release media.** Add screenshots and a 60–90 second demo/GIF using synthetic, openly licensed, or explicitly authorized content only. Depends on: M7.5.
- [ ] **M7.9 — Audit repository and package.** Check for recordings, transcripts, manifests/databases, logs, credentials, model weights/caches, debug symbols/content, licenses, and reproducibility metadata. Depends on: M7.4 and M7.7–M7.8.
- [ ] **M7.10 — Publish the first GitHub Release.** Tag the verified version, attach the approved artifact/checksums, publish notes/limitations, and verify download/install. Publishing is an external action and requires explicit user authorization at execution time. Depends on: M7.5–M7.9.

## M7 required tests

- [ ] CI unit/integration suite passes from a clean checkout.
- [ ] Packaged app smoke tests cover launch, paths, device enumeration, recording, worker spawn/cancel, inference, editing, TXT/DOCX export, recovery, and uninstall behavior.
- [ ] Clean Windows 10 and Windows 11 tests run without separately installed Python; exact tested builds are recorded.
- [ ] GPU test and forced CPU-only test pass from packaged installation.
- [ ] First-use model tests cover success, insufficient disk, interrupted/corrupt download, retry, and cache reuse.
- [ ] Offline packaged end-to-end test passes after model acquisition.
- [ ] Word/Google Docs export compatibility is rechecked from the packaged build.
- [ ] Repository/package privacy and license audits pass.
- [ ] Release artifact checksum and downloaded-install smoke test pass before announcement.

## M7 acceptance criteria / exit gate

- [ ] A user can install/launch the app on documented clean Windows systems without installing Python.
- [ ] The user can understand and complete model acquisition and GPU/CPU selection/fallback.
- [ ] The packaged app completes the accepted record → local transcribe → merge/edit → TXT/DOCX workflow.
- [ ] Models, private recordings, user transcripts, and local session data are absent from Git and the distributed application package.
- [ ] README and release notes state planning-derived scope, measured results, privacy behavior, consent responsibility, and known limitations accurately.
- [ ] CI and all required packaged/manual checks pass.
- [ ] The authorized GitHub Release is downloadable, checksum-verifiable, and installable.
