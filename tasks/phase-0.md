# Phase 0 tasks

Ordered. Each task ends with a check that fails if the task was not actually done.
Nothing here touches perch code.

---

## Task 1 — Upgrade llama-swap to v279+

**Do:** replace the v197 binary in `/mnt/AI/AI_Runtimes/llama-swap/`. Keep the old one as
`llama-swap.v197.bak` until the last task passes.

**Check:** `./llama-swap --version` reports ≥ v279, and `strings llama-swap | grep -c comfyui`
is non-zero (it is 0 on v197).

**Revert:** move the backup back.

---

## Task 2 — Move audio.cpp models under swap

**Do:** one audio.cpp server entry per *backend*, not per mode. audio.cpp allows multiple
models in one process; the A/B files used separate servers only for isolation.

- GPU server: `backend: cuda`, holds `qwen3-clone` (BF16).
- CPU server: `backend: cpu`, holds `pocket-stream`, `pocket`, `qwen3-asr`,
  `qwen3-asr-stream`.

Each becomes a swap model with `cmd` starting the respective audio.cpp server.
`max_loaded_models: 1` per process.

**Check:** `curl :8080/v1/models` lists all five; requesting `qwen3-clone` produces audio
identical in length (±2%) to `output/ab-test/audiocpp_bella_bf16.wav`.

**Revert:** remove the entries; the old A/B JSON files still work standalone.

⚠ Open: whether swap can route *TTS-specific* paths to a model (`/v1/audio/speech`). Verify
before writing config — if swap only routes OpenAI-compatible chat paths, audio needs a
`proxy:` entry per model, which changes the shape. **Test first, do not assume.**

---

## Task 3 — Add ComfyUI as a swap model

**Do:** `comfyui_auto` entry using swap's documented ComfyUI support: `cmd` launching
`/media/theww/AI/ComfyUI-Easy-Install/python_embeded/bin/python -s ComfyUI/main.py --listen
127.0.0.1 --port ${PORT} --cpu-vae`, plus `cmdStop` and `checkEndpoint: /`.

Everything else — grouping, TTL, eviction — is **whatever swap's example config says**.
Copy it, do not tune it. If swap does not evict ComfyUI on its own, that is fine.

**Check:** the process starts when swap decides to start it, `GET /running` lists
`comfyui_auto` while it is up, and it stops when swap stops it. No orphan process.

**Revert:** remove the entry.

---

## Task 4 — Measure and record VRAM per model

**Do:** load each model alone via swap, read `GET /api/performance` and `nvidia-smi`, record
the real number in the config comment and in `research/`.

**Check:** every model entry in `config.yaml` has a measured VRAM figure with the date.
No figure is copied from the old doc without re-measuring.

---

## Task 5 — Retire the Toolbox API from the inference path

**Do:** point the Hermes custom provider directly at swap (`127.0.0.1:8080`), or keep `:8000`
if the Toolbox still provides something wanted. **Decision required** — do not assume.

If retiring: the plugin's tool endpoints must keep working, which means the plugin needs its
own path to whatever it used the Toolbox API for. Verify per tool before removing anything.

**Check:** Hermes chat works with the Toolbox API stopped. Every plugin tool still returns
the same result as before.

**Revert:** restart the Toolbox API, restore the provider URL.

---

## Task 6 — Confirm the whole plane from one place

**Do:** with only swap running, verify `/running`, `/api/performance` and `/v1/models`
describe every process on the machine.

**Check:** kill swap → everything dies with it. Start swap → nothing loads until requested.

**This is the gate for phase 1.** The panel can be designed against `/running` alone only if
this task passes.
