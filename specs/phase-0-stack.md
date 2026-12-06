# Phase 0 — make llama-swap the whole inference plane

**Goal:** every model server on this machine — LLM, TTS, ASR — is started, stopped and
accounted for by llama-swap. ComfyUI is not a model server and does not go under swap:
it is a long-lived application supervised by systemd --user (`comfyui.service`,
loopback :8188), started and stopped with `systemctl --user`, never swapped or evicted.

**Why first:** perch is a panel over a state that does not exist yet. Settle the plane, then
panel it.

**Not in scope:** perch code, and any coordination logic. Phase 0 ends with swap serving
every model server and ComfyUI supervised by systemd. VRAM coordination between ComfyUI
and the LLMs (the OOM problem) is deliberately the next discussion, on top of this layout.

## Acceptance

1. `llama-swap` v279+ running, `GET /running` lists every model below.
2. Chat, TTS and ASR all work through swap at the same quality as today.
3. ComfyUI runs as the systemd --user unit `comfyui`: `systemctl --user start/stop` work,
   `journalctl --user -u comfyui` carries its logs, `:8188` responds while active.
4. `GET /api/performance` returns per-device series.

## What D12 removes (no task needed — it deletes itself)

The point of D12 is that the LLM policy layer ceases to exist rather than being ported:

| Thing | Fate |
|---|---|
| `preset_profile` incl. `coding` | deleted — `coding` was unreachable |
| `reasoning_effort` → `reasoning_budget_tokens` | deleted — llama.cpp only honours `none` |
| think-tag stripping | deleted — off by default; `--reasoning-format deepseek` does it natively |
| `/v1/client/llm-config` | deleted — fed the old control surface |
| `/v1/chat/completions` proxy | deleted — Hermes goes to swap directly |

All of that lives in the Toolbox API and disappears when Task 5 stops it. Nothing here ports
it. The LLM-side work is only what Task 3 puts into swap's config.

## Current state (verified)

- Installed binary: **v197** (`cc77139f`, 2026-03-02) — no `/comfyui`, no `/api/performance`.
  Upgrade is a hard prerequisite.
- Config: `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`, 101 lines, `routing.router.use`
  absent (defaults to `group`).
- Models already defined: `embedding` (persistent group), `qwen-27B-Q2`, `qwen-27B-IQ4`,
  `glm46v-vision` (mutually exclusive group).
- audio.cpp is installed at `/mnt/AI/AI_Runtimes/audio.cpp/audiocpp_server`, with the bella
  voice reference in `voice-library/`. No server config exists yet — Task 2 writes it.
- Hermes currently reaches inference through a custom provider named `Toolbox` at `:8000`,
  with TTS via a command wrapper from the same plugin. Both go in Task 5.

## Model inventory to place under swap

| Model | Engine | Backend | Notes |
|---|---|---|---|
| `qwen-27B-Q2` | llama.cpp | GPU ~14,399 MiB | already in config |
| `qwen-27B-IQ4` | llama.cpp | GPU | already in config |
| `glm46v-vision` | llama.cpp | GPU ~10.2 GiB | already in config |
| `embedding` | llama.cpp | GPU/CPU fallback | already in config |
| Pocket TTS | audio.cpp | **CPU** | per `docs/audio.cpp/models/pocket_tts.md` |
| Qwen3 ASR | audio.cpp | **CPU** | per `docs/audio.cpp/models/qwen3_asr.md` |
| Qwen3 TTS Base | audio.cpp | **GPU** BF16 | per `docs/audio.cpp/models/qwen3_tts.md` |

Per-model details — family names, voice selection, request options — are **not listed here on
purpose**. They are read from each model's doc at setup time, because the three families
disagree and a summary would get it wrong.

Pocket and ASR stay CPU — that is their value. They add zero VRAM pressure and can coexist
with the LLM.

ComfyUI is not in the table and never goes under swap: it is a long-lived app supervised
by systemd --user (Task 4).

## Constraints carried over

- Qwen TTS **BF16**, not Q8 — Q8 measured "too mechanical" by ear.
- Pocket-TTS **must** stay CPU-only.
- ASR is Qwen3-ASR 0.6B Q8 (WER 5.9% vs whisper 14.7% on the user's own accent).
- Do not remove or rewrite the old Toolbox repo on disk. It is reference.
- The Hermes plugin stays installed; the **API server** is what gets stopped. Anything in the
  plugin that needed the API goes inert — it is reference, not a path forward. See Task 4.
- A custom voice's files live with its model under `/mnt/AI/Models/GGUF/` (our convention, not
  a doc requirement). Nothing in the new setup may depend on the Toolbox to resolve a voice.
- Additive first; a revert path must exist at every step.
- **No coordination design.** If swap needs a knob to make something work, set it as swap's
  docs say and move on. Do not build a layer over it.
