# Product Requirements Document

## Document status

- **Product:** Windows Audio Transcriber
- **Platform:** Windows 10 and Windows 11
- **Stage:** Planning; M0 feasibility work has not started
- **Primary specification:** [`PROJECT_PLAN.md`](PROJECT_PLAN.md)
- **Scope:** MVP only

This document turns the approved project plan into testable product requirements. If the documents conflict, `PROJECT_PLAN.md` defines product scope; implementation uncertainties must be validated in the milestone that owns the relevant engineering work rather than through an unreviewed scope change. M0 is limited to the focused command-line feasibility questions defined in `TASKS.md`.

## Purpose and target users

Windows Audio Transcriber is a local desktop application for recording Windows system output and, optionally, the user's microphone into separate audio files. After recording stops, it transcribes each channel locally in its selected source language, merges the results in chronological order, and lets the user edit and export the transcript.

The primary users are:

- People turning English-language course or lecture audio into editable English notes.
- People creating Turkish transcripts of online meetings, including their own microphone contribution.
- Privacy-conscious users who do not want recording audio or transcript content sent to a cloud transcription service.
- Users who need an auditable distinction between remote/system audio (`Sistem`) and their own microphone (`Ben`), without identifying individual remote speakers.

The product prioritizes reliable capture and measured transcription quality over real-time output.

## Primary use cases

### English lesson

The user selects the `İngilizce Ders` preset, which sets system audio to English and disables the microphone by default. The app records the lesson's system audio, transcribes it after recording ends, and provides an editable transcript for TXT or DOCX export.

### Turkish meeting

The user selects the `Türkçe Toplantı` preset. The app records Turkish system audio and the user's Turkish microphone into independent WAV files. It transcribes the files independently, orders segments using internal timing, and displays `Sistem` and `Ben` labels.

### Custom bilingual channel configuration

The user selects `Özel` and chooses English or Turkish separately for system audio and microphone. This is same-language transcription per channel, not translation; for example, English system audio remains English while Turkish microphone audio remains Turkish.

### Recovery and reprocessing

After an interruption, the user can discover a recoverable session and retain all safely written audio. After a successful recording, the user can re-run transcription with supported model/settings without recording again.

## Functional requirements

### Session setup and consent

- **FR-001:** The app shall provide `İngilizce Ders`, `Türkçe Toplantı`, and `Özel` presets.
- **FR-002:** The user shall be able to name the session, choose a storage location, choose the system output/loopback device, and select `en` or `tr` for system audio.
- **FR-003:** The user shall be able to enable or disable microphone capture, select an input device when enabled, and independently select `en` or `tr` for that channel.
- **FR-004:** Before recording starts, the app shall display a recording-consent reminder and require an affirmative acknowledgement.
- **FR-005:** The app shall not present the reminder as legal advice or claim that acknowledgement makes a recording lawful.

### Recording

- **FR-010:** The app shall capture Windows system output through WASAPI loopback to a lossless PCM WAV asset.
- **FR-011:** When enabled, the app shall capture the microphone concurrently to a separate lossless PCM WAV asset.
- **FR-012:** System and microphone samples shall never be intentionally mixed into one raw recording.
- **FR-013:** The recording UI shall expose elapsed time, per-active-channel level/activity, channel status, and available disk space.
- **FR-014:** The user shall be able to start, pause, resume, and finish a recording.
- **FR-015:** A pause/resume operation shall preserve a shared session timeline so later merging remains deterministic.
- **FR-016:** Audio shall be written incrementally; the implementation shall not retain an entire long recording only in memory.
- **FR-017:** The app shall detect and report actionable conditions including no usable device, prolonged/no input, buffer overflow or dropped data when observable, device loss, write failure, and insufficient disk space.
- **FR-018:** When one channel fails, the app shall identify the affected channel and preserve data already written for both channels.

### Local post-recording transcription

- **FR-020:** Transcription shall begin only after recording is finished; the MVP shall not produce live transcript text.
- **FR-021:** The app shall use local `faster-whisper` inference and shall not upload audio or transcript content for processing.
- **FR-022:** Each active channel shall be transcribed independently using the language explicitly selected by the user; automatic language detection shall not override that choice.
- **FR-023:** The supported source/output languages in the MVP shall be English and Turkish.
- **FR-024:** The app shall support Whisper `large-v3` as the accuracy-oriented candidate and `turbo` as the speed-oriented candidate, subject to M0 validation and measured defaults.
- **FR-025:** The app shall use a supported GPU when available and fall back to CPU with a clear status or warning when GPU initialization fails or is unavailable.
- **FR-026:** The app shall store unmodified model segment output, including internal timestamps and inference settings, as raw transcript data.
- **FR-027:** The app shall support an optional technical-term/initial prompt supplied to the transcription engine.
- **FR-028:** The user shall see processing progress, active channel/model, cancellation, failure details, and retry/reprocess controls.

### Merge and editing

- **FR-030:** The app shall map channel-relative segment timestamps onto a common monotonic session timeline and merge deterministically.
- **FR-031:** With both channels active, displayed transcript content shall be labeled `Sistem` or `Ben`; it shall not infer identities among remote speakers.
- **FR-032:** Consecutive compatible segments from one source may be grouped into readable paragraphs without changing their words or destroying the raw segments.
- **FR-033:** For a system-only lesson, the app shall support a plain transcript layout without repetitive source labels.
- **FR-034:** Internal timestamps shall be retained but not displayed in the MVP transcript UI or default exports.
- **FR-035:** The user shall be able to edit, save, reopen, and find/replace within an edited transcript.
- **FR-036:** Raw model output and the user's edited transcript shall be stored as distinct versions.
- **FR-037:** The app shall not silently rewrite the transcript with an LLM or other generative correction step.

### Sessions, export, and deletion

- **FR-040:** The app shall maintain a local session history and identify incomplete/recoverable sessions at startup.
- **FR-041:** A session manifest shall record identity, configuration, state, paths, timestamps, active channels, selected languages, model/settings, and recoverability information.
- **FR-042:** The user shall be able to export the current edited transcript to TXT and DOCX.
- **FR-043:** Export shall preserve source labels and paragraph order, and DOCX shall open correctly in supported test versions of Microsoft Word and Google Docs import.
- **FR-044:** Raw audio and raw transcript data shall be retained by default, including after an edited transcript or export is produced.
- **FR-045:** Deletion of raw audio or raw transcript data shall require an explicit, targeted user action plus a clear confirmation describing what will be permanently removed.
- **FR-046:** Reprocessing shall create or retain enough version metadata to avoid overwriting the prior raw result without an explicit user choice.

### Models and packaging

- **FR-050:** Model weights shall not be bundled into the application package; the app shall provide an understandable first-use download flow.
- **FR-051:** Model downloads shall display model identity, approximate requirements when known, progress, cancellation/failure, and retry behavior.
- **FR-052:** The packaged MVP shall run on a clean supported Windows machine without a separately installed Python interpreter.

## Non-functional requirements

### Reliability and data integrity

- **NFR-001:** A 60-minute acceptance recording shall complete with zero detected lost audio blocks under the defined reference test setup. A 120-minute run remains a manual robustness test.
- **NFR-002:** Completed audio blocks shall survive an unexpected application termination, subject to the explicitly tested maximum unflushed write window.
- **NFR-003:** Persistent state changes shall be recoverable and idempotent; reopening a session shall not duplicate or silently discard transcript data.
- **NFR-004:** Raw capture assets are immutable inputs. Resampling, channel conversion, and transcription-ready audio shall be derivatives.

### Responsiveness and resource use

- **NFR-010:** Recording and transcription work shall not block the Qt UI event loop.
- **NFR-011:** Resource-intensive transcription shall not run concurrently with active recording in the MVP.
- **NFR-012:** Performance shall be reported as measured transcription time/audio duration, peak VRAM, and peak RAM for a named device, model, and settings; no unmeasured speed claim is permitted.

### Quality and testability

- **NFR-020:** Transcription quality shall be evaluated with WER against permissioned, manually verified English and Turkish references.
- **NFR-021:** Initial WER values are baselines. The project-plan thresholds (English ≤8%, Turkish ≤12% on clean representative samples) are provisional goals, not product guarantees, and must be revisited after M0/M6 evidence.
- **NFR-022:** Capture, persistence, transcription, merging, and export boundaries shall be testable with fakes or fixtures in CI; hardware-dependent WASAPI tests shall run manually on Windows hardware.
- **NFR-023:** Errors and logs shall be actionable while avoiding transcript text or other content payloads by default.

### Privacy and security

- **NFR-030:** Audio processing and transcription shall be local. Network access may be used to obtain application/model artifacts, but never to upload session content in the MVP.
- **NFR-031:** No account, cloud synchronization, analytics upload, or telemetry containing session data is part of the MVP.
- **NFR-032:** Session data shall reside in a user-visible or documented local location and shall not be committed to Git.
- **NFR-033:** The application shall not claim to encrypt local data unless encryption is implemented and verified. Local files inherit the protections of the user's Windows account, filesystem, device, and backup configuration.

### Compatibility and accessibility

- **NFR-040:** Supported production targets are Windows 10 and Windows 11; exact tested editions/builds and hardware shall be published with releases.
- **NFR-041:** Essential controls and status must be available by text and keyboard, not color or audio meters alone.
- **NFR-042:** English and Turkish content shall round-trip through storage, editing, TXT, and DOCX using Unicode without corruption.

## MVP scope

The MVP includes:

- Windows 10/11 desktop UI built with Python and PySide6.
- Default/selectable WASAPI system loopback recording.
- Optional, separately recorded microphone input.
- English and Turkish language selection per channel.
- Post-recording local transcription using validated faster-whisper configurations.
- Internal timestamp-based merge with `Sistem` and `Ben` source attribution.
- Raw/edited transcript separation, editing, find/replace, and persistence.
- Local session history, interruption recovery, and reprocessing.
- TXT and DOCX export.
- GPU operation with CPU fallback.
- A standalone Windows package and first-use model download.
- Consent reminder and explicit deletion confirmation.

## Explicit non-goals

The MVP does not include:

- Live or streaming transcription.
- Translation between languages.
- AI-generated summaries, action items, rewriting, or silent transcript correction.
- Speaker diarization, remote-speaker identification, or assigning participant names.
- Per-application audio selection as a committed feature. The supported MVP baseline is selected Windows output-device loopback; any future feasibility investigation is outside the focused M0 scope.
- Echo cancellation or removal of system-audio bleed from microphone recordings.
- User-visible timestamps.
- Cloud transcription, accounts, synchronization, sharing, or collaboration.
- macOS, Linux, mobile, browser-extension, or web-app support.
- A bundled Whisper model.
- A promised accuracy percentage before a documented benchmark exists.

## User flows

### Create and record a session

1. User chooses `Yeni Kayıt`.
2. User selects a preset or custom channel/language settings.
3. App validates device availability, write location, disk space, and configuration.
4. App presents the consent reminder; the user acknowledges responsibility for obtaining required permission.
5. User starts recording; the app creates the session and separate active-channel files.
6. User may pause/resume while the app maintains the shared internal timeline.
7. User finishes; the app safely closes capture assets and marks the session ready for processing.

### Transcribe and review

1. User selects a supported model/mode or accepts the validated default.
2. App processes each channel locally using its selected language and stores raw segments.
3. App maps segments to the common session clock, sorts them, and creates a presentation transcript.
4. User reviews and edits a distinct edited version.
5. User saves and can later reopen the session without losing raw input or raw model output.

### Export

1. User opens a completed transcript.
2. User chooses TXT or DOCX and a destination.
3. App writes the edited content in chronological order with the appropriate source-label layout.
4. App confirms success or reports an actionable failure without deleting session data.

### Recover an interrupted session

1. At startup, the app detects a nonterminal manifest or unfinished capture artifact.
2. It reports which channels/files are recoverable and any known loss window.
3. User opens the recovered session, reviews it, and can continue with transcription when the audio is valid.
4. Recovery updates metadata but does not destroy the original recovered assets.

### Delete raw data

1. User explicitly selects raw audio and/or raw transcript data for a named session.
2. App identifies the exact files and explains that reprocessing/audit capability may be lost.
3. User confirms the irreversible deletion.
4. App deletes only the selected assets, records the resulting session state, and reports failures.

## Acceptance criteria

The MVP is accepted only when all of the following are demonstrated on documented Windows test systems:

- System loopback and optional microphone are saved into separate valid PCM WAV files.
- A 60-minute reference recording has zero detected lost blocks and preserves all completed blocks after the defined crash-recovery test.
- English and Turkish samples are transcribed locally in the user-selected language after recording has stopped.
- At least one supported model runs on the target GPU, and loss of/unavailability of GPU produces an understandable CPU fallback rather than an unexplained crash.
- Separate-channel segments are deterministically merged on the internal session timeline and every displayed dual-channel block has the correct source label.
- Internal timestamps support merging but are absent from the default user-facing transcript and export.
- The user can edit, save, close, reopen, find/replace, reprocess, and export a session.
- TXT and DOCX preserve Unicode, paragraph order, and source labels; DOCX passes the documented Word and Google Docs import checks.
- Raw audio and raw transcript output remain intact unless the user completes a targeted deletion confirmation.
- No session content is sent to a network endpoint during capture, transcription, editing, or export, as verified by design review and an offline end-to-end test after model acquisition.
- A packaged build launches and completes the supported workflow on a clean Windows machine without a separate Python installation.
- Automated unit/integration tests and required manual Windows/hardware tests pass; measured WER/performance results name the dataset, hardware, model, and settings.

Milestone-level acceptance criteria and required tests are defined in [`TASKS.md`](../TASKS.md).

## Privacy and recording consent

- Recording laws and workplace policies vary by jurisdiction and context. The user is responsible for determining whether recording is permitted and for obtaining all required participant, employer, institution, or platform consent.
- Before every new recording, the product shall display a concise reminder to obtain permission and require affirmative acknowledgement. This is a safety reminder, not a legal determination.
- The product shall make recording state visible and shall not provide a covert-recording mode.
- Session content stays local during the MVP workflow. Model or application downloads are distinct from session processing and must not include audio, transcripts, titles, prompts, or other session content in requests.
- Raw audio, raw segment output, and edited transcript data are retained by default. The user controls explicit deletion and is warned before irreversible removal.
- Logs shall prefer event codes, device metadata, durations, and stack information over recorded words. Transcript/audio payloads must not be logged by default.
- Real meeting recordings, user transcripts, local session databases/manifests, and model files must remain outside Git. Only permissioned synthetic or openly licensed fixtures may be committed, with provenance documented.
- The application shall clearly document its local storage location and remind users that OS backups, synced folders chosen by the user, malware, or other local accounts may affect confidentiality. The MVP does not promise application-level encryption.
