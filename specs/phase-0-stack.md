# Phase 0 — make llama-swap the whole inference plane

**Goal:** every inference process on this machine — LLM, TTS, ASR, ComfyUI — is started,
stopped and accounted for by llama-swap. Nothing runs outside it.

**Why first:** perch is a panel over a state that does not exist yet. Settle the plane, then
panel it.

**Not in scope:** perch code, and any coordination logic. Phase 0 ends with swap serving
everything and a documented config. How ComfyUI behaves is **whatever swap does natively** —
we do not design around it.

## Acceptance

1. `llama-swap` v279+ running, `GET /running` lists every model below.
2. Chat, TTS and ASR all work through swap at the same quality as today.
3. ComfyUI is a swap model entry and appears in `/running` when running.
4. `GET /api/performance` returns per-device series.

## Current state (verified)

- Installed binary: **v197** (`cc77139f`, 2026-03-02) — no `/comfyui`, no `/api/performance`.
  Upgrade is a hard prerequisite.
- Config: `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`, 101 lines, `routing.router.use`
  absent (defaults to `group`).
- Models already defined: `embedding` (persistent group), `qwen-27B-Q2`, `qwen-27B-IQ4`,
  `glm46v-vision` (mutually exclusive group).
- audio.cpp configs exist as A/B test files only (`ab-server-bf16.json`, `ab-pocket.json`,
  `ab-asr.json`), each its own server on ports 8189/8190/8191. Separate servers per mode is
  an artifact of testing, not a requirement.
- Hermes currently reaches inference through a custom provider named `Toolbox` at `:8000`,
  with TTS via a command wrapper from the same plugin. Both go in Task 4.

## Model inventory to place under swap

| Model | Engine | Backend | Source of truth |
|---|---|---|---|
| `qwen-27B-Q2` | llama.cpp | GPU ~14,399 MiB | already in config |
| `qwen-27B-IQ4` | llama.cpp | GPU | already in config |
| `glm46v-vision` | llama.cpp | GPU ~10.2 GiB | already in config |
| `embedding` | llama.cpp | GPU/CPU fallback | already in config |
| Qwen3-TTS clone (bella) | audio.cpp | **GPU** BF16 | `ab-server-bf16.json` |
| Pocket-TTS streaming | audio.cpp | **CPU** | `ab-pocket.json` (`pocket-stream`) |
| Pocket-TTS offline | audio.cpp | **CPU** | `ab-pocket.json` (`pocket`) |
| Qwen3-ASR offline | audio.cpp | **CPU** | `ab-asr.json` (`qwen3-asr`) |
| Qwen3-ASR streaming | audio.cpp | **CPU** | `ab-asr.json` (`qwen3-asr-stream`) |
| ComfyUI | ComfyUI 0.34.2 | GPU, lazy | `/media/theww/AI/ComfyUI-Easy-Install` |

Pocket and ASR stay CPU — that is their value. They add zero VRAM pressure and can coexist
with the LLM.

## Constraints carried over

- Qwen TTS **BF16**, not Q8 — Q8 measured "too mechanical" by ear.
- Pocket-TTS **must** stay CPU-only.
- ASR is Qwen3-ASR 0.6B Q8 (WER 5.9% vs whisper 14.7% on the user's own accent).
- Do not remove or rewrite the old Toolbox repo on disk. It is reference.
- In Hermes, the plugin stays registered (it is the integration reference); the **API server**
  is what gets stopped. See Task 4.
- Additive first; a revert path must exist at every step.
- **No coordination design.** If swap needs a knob to make something work, set it as swap's
  docs say and move on. Do not build a layer over it.
