# Task 2 — Audio models under swap, one model at a time

**Source:** `PHASES/PH-0/phase-0.md` → Task 2
**Related specs:** `specs/phase-0-stack.md`, `specs/directives.md`

## Objective

Put the three audio.cpp models under llama-swap v279 — Pocket TTS (CPU), Qwen3 ASR (CPU),
Qwen3 TTS Base/CustomVoice (GPU, BF16) — one model at a time: read *its own* doc,
implement, test, and only then move to the next. Then decide the process layout
(one audio.cpp per backend vs per model) by testing, not guessing.

## Ground rules (from the phase doc)

- Each model is configured from its own doc only. No model is configured from another
  model's doc or from a summary.
- Artifacts go under `tests/inference/audio/` (`tts/`, `stt/`, `samples/` exist).
- Swap-side facts come from **v279 docs** (GitHub tag `v279` / release tarball), never from
  the stale v197 checkout in `/mnt/AI/AI_Runtimes/llama-swap/` (see task-1 note).
- The open routing question (⚠) is resolved by a live test on v279 during 2a: swap routes
  `v1/audio/speech`, `v1/audio/transcriptions`, `v1/audio/voices` per the v279 README —
  confirmed live before the config shape is considered settled.

## Decisions (user, 2026-12-05)

- **2a uses the full PocketTTS** (`pocket_tts` family, on-disk
  `pocket-tts-english-q8_0.gguf`, the family's default package, voice `alba`, CPU via
  `--backend cpu`). Deviation from the phase doc: `docs/audio.cpp/models/pocket_tts.md`
  documents the *Small* family (`pocket_tts_small`), which is not on disk; the model
  actually downloaded (Dec 4, both quants, 26 voice embeddings) is the full PocketTTS.
  Per the task's own rule ("read the doc for the model in front of you"), the source of
  truth for 2a is the model's own on-disk spec
  `/mnt/AI/AI_Runtimes/audio.cpp/model_specs/pocket_tts.json` (tasks `tts`/`clone`,
  modes offline/streaming, CPU-friendly).
- **CUDA 12 runtime libs** live in a dedicated venv at
  `/mnt/AI/AI_Runtimes/cuda-libs/.venv` (uv, wheels only: cublas, cuda-runtime, cufft,
  nccl — no torch, no code). llama-swap sets `LD_LIBRARY_PATH` to its lib dirs in each
  model's `env`. Rationale: no system CUDA toolkit exists (dpkg/ldconfig/apt history all
  clean; only pip wheels inside project venvs); both `audiocpp_server` and `llama-server`
  are CUDA-12-linked and cannot start in a clean environment today (verified live). A
  runtime-owned venv keeps the plane independent of the Toolbox repo that Task 4 retires.
  Revert: delete the folder.

## Checklist

### 2a — Pocket TTS (CPU)

- [x] `docs/audio.cpp/models/pocket_tts.md` read — it documents the *Small* family;
      user decision (recorded above): use the on-disk **full PocketTTS**
      (`pocket_tts` family, `pocket-tts-english-q8_0.gguf`, voice `alba`), configured
      from its own on-disk spec `model_specs/pocket_tts.json`
- [x] Entry + swap model written: `pocket_tts` in `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`
      (CPU via `--backend cpu`, CUDA runtime via cuda-libs `LD_LIBRARY_PATH`, new
      non-exclusive `Audio` group)
- [x] One sentence synthesized through swap → `tests/inference/audio/tts/pocket_tts_alba.wav`
      (HTTP 200 via `POST :8080/v1/audio/speech`, 211 KB, 24 kHz mono PCM)
- [x] User listened: it says the sentence (confirmed 2026-12-05)
- [x] Live confirmation on v279 that swap routes `/v1/audio/speech` to the model —
      ⚠ resolved: routing works; request reached the audio.cpp child and returned audio.
      Also verified: `pocket_tts` appears in `:8080/v1/models` and `/running` while up;
      killing swap kills the audio child (no orphans)

### 2b — Qwen3 ASR (CPU)

- [x] `docs/audio.cpp/models/qwen3_asr.md` read; entry written from it alone
      (`qwen3_asr` family, task `asr`, `qwen3-asr-0.6b-q8_0.gguf` per the stack spec,
      CPU, English default via `--request-option language=English`; no forced aligner —
      the task needs transcript text only)
- [x] `tests/inference/audio/samples/voice_recording.wav` transcribed through swap —
      `POST :8080/v1/audio/transcriptions` (multipart) → HTTP 200, RTF 0.40 on CPU;
      44.1 kHz input accepted without pre-resampling (verified by the correct transcript)
- [x] Response saved in `tests/inference/audio/stt/qwen3_asr_voice_recording.json` and
      text read back: "This is a test to see if the TTS model records perfectly my voice
      and understands what I'm saying. Do my pretty heavy Italian accent. Very good."

### 2c — Qwen3 TTS Base / CustomVoice (GPU, BF16)

- [x] `docs/audio.cpp/models/qwen3_tts.md` read; entry written from it alone
      (`qwen3_tts` family, task `tts`, `qwen3-tts-12hz-1.7b-base-bf16.gguf` per the
      BF16 constraint, `--backend cuda`, bella reference via `--voice-ref` +
      `--reference-text` from `voices/bella.wav`/`bella.txt`)
- [x] Synthesized with the bella voice through swap →
      `tests/inference/audio/tts/qwen3_tts_bella.wav` (HTTP 200 via
      `POST :8080/v1/audio/speech`, 253 KB, 24 kHz mono)
- [x] Output in `tests/inference/audio/tts/`; user listened (confirmed 2026-12-05)
- [x] Group placement: `qwen3_tts` joins the `Exclusive` group (mutually evicts with
      the ~10-15 GiB LLMs; a ~4 GiB GPU model cannot share the 16 GiB card with them);
      CPU `Audio` group made `persistent` so Pocket TTS / ASR survive exclusive loads,
      per the stack spec ("zero VRAM pressure, coexist with the LLM")

### Layout decision (only after all three work)

- [x] Tested: one `audiocpp_server` process (server config with a two-model array,
      `--backend cpu --max-loaded-models 2`) served `pocket_tts` speech, then
      `qwen3_asr` transcription, then `pocket_tts` speech again — all HTTP 200 on the
      same process, no restart. The runtime **does** support multiple models per process.
- [x] Layout decided: **one audio.cpp process per model** (current config). The
      runtime's multi-model capability does not translate to llama-swap: swap's unit
      of routing and accounting is the model entry. A per-backend layout would either
      conflate TTS/ASR under one swap model id (no distinct model addressing for
      Hermes, Task 4) or duplicate a multi-model process per swap entry (double RAM,
      double eager-load latency — both models load at process start). Per-model
      entries give `/running` and `/api/performance` one entry per model, which is
      what phase-0 acceptance requires.

### Whole-task checks

- [x] `curl :8080/v1/models` lists every audio model — verified during the 2c run:
      `embedding, glm46v-vision, pocket_tts, qwen-27B-IQ4, qwen-27B-Q2, qwen3_asr, qwen3_tts`
- [x] Each sub-task's artifact exists under `tests/inference/audio/`:
      `tts/pocket_tts_alba.wav`, `stt/qwen3_asr_voice_recording.json`,
      `tts/qwen3_tts_bella.wav`
- [x] A request through swap reaches audio.cpp at all — verified live in 2a; the ⚠
      is closed: swap v279 routes `/v1/audio/speech` and `/v1/audio/transcriptions`
      to models by id. Config shape unchanged by it.
- [x] `PHASES/PH-0/phase-0-notes.md` updated
- [x] Final Brief written below
- [x] Committed

## Revert

Remove the audio entries from `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`; audio.cpp
still runs standalone (`/mnt/AI/AI_Runtimes/audio.cpp/audiocpp_server`).

## Layout decision

**One audio.cpp process per model.** Tested live: a single `audiocpp_server` with a
two-model config served both models without a restart, so the runtime supports
per-backend — but under llama-swap the model entry is the unit of routing and
accounting, so per-model entries are the correct shape (details in the checklist above).

## Follow-up (2026-12-05) — per-request voice selection

The hardcoded voices are defaults only; both TTS models accept a per-request `voice`
in the `/v1/audio/speech` body (verified live through swap):

- **pocket_tts**: any of the 25 packaged embedding voices (`alba` default;
  `michael`, `vera`, ... tested). No config change was needed.
- **qwen3_tts**: `--voice-dir .../voices` in the cmd exposes named reference voices.
  Per the upstream server README, `voice_dir` supports a `prompt_text` mapping file
  (`<name>|<transcript>` lines); a request `{"voice": "<name>"}` selects
  `<name>.wav` **and the transcript is injected server-side** — full ICL clone
  quality with no `reference_text` and no `x_vector_only_mode` in the request.
  Created `voices/prompt_text` from the existing bella/clara `.txt` transcripts.
  Verified: clara by name only → HTTP 200, confirmed full-quality by ear
  (`tests/inference/audio/tts/qwen3_tts_clara.wav`). The per-voice `.txt` files are
  now reference only; `prompt_text` is the operative mapping. Adding a voice =
  drop `<name>.wav` in the voices folder + a line in `prompt_text`.

Voice listings: both entries set llama-swap `capabilities.voices`, so
`GET /v1/audio/voices?model=<id>` is answered from config and **does not start the
model** (verified: `/running` empty after listing both). pocket_tts lists its 25
embedding names (the upstream server cannot enumerate GGUF-embedded voices);
qwen3_tts lists `bella, clara` — must be kept in sync when a voice is added.

## Final Brief

Done. All three audio models are under llama-swap v279 and verified end-to-end through
swap, one at a time, each from its own doc:

- **2a Pocket TTS** — full PocketTTS (`pocket_tts`, english q8_0, voice alba, CPU).
  `POST :8080/v1/audio/speech` → `tests/inference/audio/tts/pocket_tts_alba.wav`,
  confirmed by ear.
- **2b Qwen3 ASR** — Qwen3-ASR 0.6B Q8 (`qwen3_asr`, CPU). The 16.4 s sample
  transcribed through `POST :8080/v1/audio/transcriptions` →
  `tests/inference/audio/stt/qwen3_asr_voice_recording.json`; RTF 0.40; 44.1 kHz input
  accepted as-is.
- **2c Qwen3 TTS** — Qwen3-TTS-12Hz-1.7B Base BF16 (`qwen3_tts`, GPU), bella voice via
  reference files. `POST :8080/v1/audio/speech` →
  `tests/inference/audio/tts/qwen3_tts_bella.wav`, confirmed by ear.

Key facts established by this task (all also in `phase-0-notes.md`):

- The ⚠ is closed: swap v279 routes `/v1/audio/speech` and `/v1/audio/transcriptions`
  by model id, verified live. The config shape did not need to change for it.
- `audiocpp_server` (0.9.7) is CUDA-linked and needs the CUDA 12 runtime even for
  `--backend cpu`. The runtime libs live in `/mnt/AI/AI_Runtimes/cuda-libs/.venv`
  (created this task, user-approved); every CUDA-linked model entry sets
  `LD_LIBRARY_PATH` to it. **The pre-existing LLM entries do not have this env yet**
  and will fail under a cleanly-started swap — to be fixed in Task 4/5.
- Layout: one process per model (tested and reasoned in the checklist above).
- Groups: CPU audio models in a persistent non-exclusive `Audio` group (coexist with
  the LLM per the stack spec); `qwen3_tts` in the `Exclusive` group with the LLMs
  (mutual eviction — it cannot share the 16 GiB card with them).
- Deviation: 2a uses the full PocketTTS, not the Small family the phase doc's
  `pocket_tts.md` describes (user decision — see Decisions).

