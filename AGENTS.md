# Repository guidance

Read these before working:

1. [`docs/PROJECT_PLAN.md`](docs/PROJECT_PLAN.md) — primary product and development specification.
2. [`docs/PRD.md`](docs/PRD.md) — testable product requirements and MVP boundaries.
3. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — proposed technical boundaries and M0 validation points.
4. [`TASKS.md`](TASKS.md) — milestone sequence, dependencies, tests, and exit gates.

## Conventions

- Target Windows 10/11 with Python, PySide6, WASAPI/PyAudioWPatch, and local faster-whisper unless an M0 result and explicit user decision approve an alternative.
- Keep domain/application logic independent of Qt, hardware, storage, and inference adapters. Preserve system and microphone as separate pipelines and immutable raw inputs.
- Use typed, focused modules; UTF-8/Unicode-safe data; versioned schemas; atomic/checkpointed persistence; privacy-safe logs; and clear user-facing failures.
- Use `pytest`. Every implementation task requires proportionate unit/integration tests plus the manual Windows/hardware verification listed in `TASKS.md`. Do not claim completion without recording verification.
- Work on one milestone at a time, in order. M0 is the first implementation milestone; do not start M1 until the M0 exit gate is satisfied.
- Do not silently expand or change scope. Record uncertain technical choices as experiments/decisions and ask the user before a product-scope change.

## Hard MVP boundaries

- No live transcription, translation, AI summaries/action items, cloud processing/sync, or speaker diarization/remote-speaker identification.
- Preserve raw audio and raw model transcript data by default. Delete them only after the user explicitly selects and confirms deletion.
- Never commit real meeting recordings, user transcripts, model files/caches, local session data/databases/manifests, or content-bearing logs. Only permissioned synthetic or openly licensed fixtures with documented provenance may enter Git.
