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

## Task 4 — Remove the Toolbox API, keep the plugin

**Do:** the plugin stays registered and working — it is the reference implementation for the
Hermes integration, and its code may be mined later. What goes is the **API server**: the
FastAPI app at `/mnt/AI/Projects/Toolbox_API` stops being part of the inference path.

Never infer the new integration from the old one. Read Hermes's docs for the correct way to
reach models and TTS, and do it that way — the outcome may look nothing like the plugin's
current wiring.

Remove, in this order:

1. **Stop and disable the Toolbox API server.** Nothing should start it. Do not delete the
   repo; it stays on disk as reference.
2. **Repoint Hermes' `Toolbox` custom provider** (`:8000`) at swap, or replace it with
   whatever Hermes provides natively for an OpenAI-compatible endpoint. Check the docs.
3. **Leave the plugin registered**, but its tools will call a dead server. Either point the
   plugin's own base URL at swap where an equivalent endpoint exists, or accept that the
   tools are inert until phase 2 rebuilds them. Record which per tool — `comfy/api.py` and
   `tts/command_wrapper.py` both hardcode `:8000` and will need a URL, not a rewrite.
4. **TTS:** `tts.provider: toolbox-pocket` and the command wrapper both go through `:8000`.
   Either repoint `TTS_BASE_URL` at swap's audio route, or switch TTS to a native Hermes
   provider. Decide by testing which works.

**Check:** with the Toolbox API stopped, Hermes chat works through swap; TTS works through
whichever path was chosen; `hermes` starts clean. Record for each plugin tool whether it
still works or is inert.

**Revert:** restart the Toolbox API and restore the provider URLs.

⚠ Snapshot `~/.hermes/config.yaml` and note the exact `:8000` call sites
(`plugins/toolbox/comfy/api.py`, `plugins/toolbox/tts/command_wrapper.py`) before starting.
This task touches providers and TTS at once.

---

## Task 5 — Confirm the whole plane from one place

**Do:** with only swap running, verify `/running`, `/api/performance` and `/v1/models`
describe every process on the machine.

**Check:** kill swap → everything dies with it. Start swap → nothing loads until requested.

**This is the gate for phase 1.**
