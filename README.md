# Windows Audio Transcriber

> **Status: M0 technical-feasibility prototype.** The repository contains a Windows command-line prototype and synthetic automated tests. Real 10-minute capture, local EN/TR model runs, model comparison, and the target-GPU exit gate still require the manual validation documented below. No GUI or later milestone has started.

## The problem

Capturing a lesson or online meeting on Windows is only useful if the audio is complete, the user's microphone can be distinguished from remote/system audio, and the resulting transcript can be reviewed without sending sensitive content to a third party. Long recordings, independent audio devices, local AI runtimes, and Windows packaging make that workflow deceptively difficult.

## Proposed solution

Windows Audio Transcriber is planned as a Python/PySide6 desktop application that records Windows system output through WASAPI loopback and optionally records the user's microphone into a separate PCM WAV file. Once recording has ended, it will transcribe each channel locally with faster-whisper, merge segments using internal timestamps, and let the user edit and export the result.

English audio remains English and Turkish audio remains Turkish. The product is a transcription tool, not a translation or meeting-intelligence service.

## Planned MVP features

- Windows 10/11 desktop interface.
- `İngilizce Ders`, `Türkçe Toplantı`, and custom presets.
- Separate system-audio and optional microphone recording.
- Independent English/Turkish language selection per channel.
- Post-recording local transcription with `large-v3` and `turbo` evaluated as candidate modes.
- GPU processing with a visible CPU fallback path.
- Chronological `Sistem` / `Ben` source labels, with timestamps retained internally but hidden from the default transcript.
- Editable transcripts with find/replace and persistent raw-versus-edited versions.
- Local session history, crash recovery, and reprocessing.
- TXT and DOCX export.

The MVP explicitly excludes live transcription, translation, AI summaries/action items, cloud processing or synchronization, speaker diarization/participant identification, macOS/Linux/mobile support, and user-visible timestamps.

## Privacy and consent

Capture, transcription, editing, and export are designed to happen on the user's computer. Model/application downloads may require network access, but session audio and transcript content must not be uploaded by the MVP.

Raw audio and raw model transcript output are retained by default so a result can be audited or reprocessed. Deletion requires an explicit, targeted confirmation. Local files are not claimed to be application-encrypted; users remain responsible for Windows account, filesystem, backup, and chosen-folder security.

Recording rules vary by jurisdiction, workplace, institution, and meeting context. Users must determine whether recording is permitted and obtain any required participant consent. The planned app will show a consent reminder before recording, but that reminder is not legal advice.

Real meeting recordings, user transcripts, model weights/caches, and local session data must stay out of Git. Repository fixtures may contain only permissioned synthetic or openly licensed material with documented provenance.

## Accuracy and reliability

No transcription accuracy has been measured for this project yet, and this README makes no accuracy guarantee. M0 will compare `large-v3` and `turbo` on permissioned English and Turkish samples, recording WER, transcription time/audio duration, RAM, VRAM, target hardware, and exact settings. The targets in the project plan are provisional quality goals and will be updated only from documented evidence.

Reliable capture is also an acceptance requirement: the planned quality gate includes a documented 60-minute test with zero detected lost audio blocks on the reference setup.

## M0 CLI

The prototype can:

- enumerate WASAPI loopback and microphone devices;
- record a selected loopback and optional microphone concurrently into independent PCM WAV files;
- checkpoint an atomic, recoverable `session.json` with settings, paths, timing references, counters, and state;
- validate finalized WAV headers and metadata;
- transcribe finalized channels independently with explicit `en`/`tr` settings using `large-v3` or `turbo`;
- persist every transcription attempt as a staged `run.json`, finalize failures without stranding the session, and explicitly recover stale/failed work with `transcribe --retry`;
- preserve raw model segments and timestamps as Unicode JSON;
- apply measured M0 Silero VAD defaults and a generic speech-region guard so silence can produce zero segments without phrase-specific filtering;
- merge the latest channel results chronologically into internal JSON and a timestamp-free `Sistem`/`Ben` TXT;
- benchmark both candidates for runtime, peak RAM, peak VRAM where NVIDIA reports it, and WER when verified references are supplied.

It deliberately has no PySide6 GUI, live transcription, translation, diarization, summaries, DOCX, session history, packaging, or destructive raw-data workflow.

See [`docs/M0_WINDOWS_SETUP.md`](docs/M0_WINDOWS_SETUP.md) for exact dependencies, installation, CLI commands, troubleshooting, and manual acceptance steps. Current evidence and unverified gates are in [`docs/M0_FEASIBILITY_REPORT.md`](docs/M0_FEASIBILITY_REPORT.md).

## Current roadmap

**M0 is the first implementation milestone.** It is a focused 2–4 day command-line feasibility prototype, not the GUI or a production-hardening phase. It must validate:

- Enumeration and recording of the selected WASAPI loopback device.
- A 10-minute simultaneous system/microphone capture into separate, valid PCM WAV files with no detected missing blocks in the reference setup.
- Local English/Turkish faster-whisper operation and successful execution of at least one model on the target RTX 5070 Ti.
- `large-v3` versus `turbo` quality/resource measurements.
- A simple chronological `Sistem`/`Ben` TXT merge using internal segment timing.
- A short report recording results and unresolved risks.

Detailed clock drift and pause mapping, crash recovery, failure hardening, production worker isolation, comprehensive CPU fallback, broad device/application testing, and frozen-build packaging are intentionally assigned to M2, M3, M6, and M7.

GUI work begins only after the M0 exit gate passes. See [`TASKS.md`](TASKS.md) for M0–M7 dependencies, checklists, required tests, and acceptance criteria.

## Project documents

- [`docs/PROJECT_PLAN.md`](docs/PROJECT_PLAN.md) — primary approved product/development specification (Turkish).
- [`docs/PRD.md`](docs/PRD.md) — product requirements, user flows, MVP boundaries, acceptance, privacy, and consent.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — proposed architecture, technical risks, alternatives, and M0 experiments.
- [`TASKS.md`](TASKS.md) — sequential implementation plan and verification gates.
- [`AGENTS.md`](AGENTS.md) — concise repository rules for coding agents and contributors.

## Development

Use Python 3.12 x64. From an activated virtual environment:

```powershell
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
python -m pytest
python -m windows_audio_transcriber doctor
python -m windows_audio_transcriber devices
```

The exact native GPU requirements and full workflow are documented in the M0 Windows setup guide. Production CPU fallback remains M3 work, and packaging remains M7 work.

This project is licensed under the repository's [MIT License](LICENSE).
