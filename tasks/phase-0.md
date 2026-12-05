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

## Task 4 — Remove the Toolbox from Hermes

**Do:** start with a clean slate. Nothing from the old implementation is to be preserved,
and **nothing is to be inferred from how it worked** — no copying its provider shape, its
command-wrapper TTS, its image settings. Read Hermes's own docs for the correct way to do
each thing, and do it that way.

Remove, in this order:

1. Plugin: drop `toolbox` from `plugins.enabled` and its `plugins.entries` block.
   Move `~/.hermes/plugins/toolbox` out of the tree (keep it — it is reference, not in use).
2. TTS: `tts.provider: toolbox-pocket` / `tts.streaming.provider: toolbox` and the entire
   `tts.providers.*` command-wrapper config. Replace with whatever Hermes supports natively
   once audio lives under swap.
3. Custom provider `Toolbox` — **delete it outright. Do not repoint it.** Then create a new
   provider entry for swap, configured the way Hermes's own docs prescribe. The old entry
   carries assumptions from the dead implementation (its model list, `discover_models`,
   `api_key: sk-local`) and repointing would inherit them. **Check Hermes's docs, do not
   assume the custom-provider shape is right.**
4. `tts_toolbox`, `toolbox_images` config keys and any `known_plugin_toolsets` entry.

**Check:** `hermes` starts with no `toolbox` references left in `config.yaml`
(`grep -i toolbox ~/.hermes/config.yaml` → empty). Chat, TTS and STT work through the new
path. No orphan skill/toolset entries in the tool list.

**Revert:** restore `config.yaml` from the pre-task copy and move the plugin directory back.

⚠ Before deleting anything, snapshot `~/.hermes/config.yaml` — this is the one task that
edits live user config, and it touches TTS, STT and providers at once.

---

## Task 5 — Confirm the whole plane from one place

**Do:** with only swap running, verify `/running`, `/api/performance` and `/v1/models`
describe every process on the machine.

**Check:** kill swap → everything dies with it. Start swap → nothing loads until requested.

**This is the gate for phase 1.**
