# PHASE 0 notes

Critical findings, deviations and issues by task. Append under the affected task.

---

## Task 1 — Upgrade llama-swap to v279+

- Binary at `/mnt/AI/AI_Runtimes/llama-swap/llama-swap` is now **v279** (8c8589e, built
  2026-12-04). Spec checks passed: `--version` ≥ v279; `strings llama-swap | grep -c comfyui`
  = 70 (was 0 on v197).
- The v197 binary is preserved as `llama-swap.v197.bak` in the same folder. **Remove it only
  after the last phase-0 task passes** (affects: Task 5 / end of phase).
- ⚠ The source checkout in that folder is **still at v197** (deliberately untouched — it
  carries local commits and local `config.yaml` changes). Consequence for later tasks
  (affects: Task 2, Task 3): the on-disk `README.md`, `config.example.yaml` and
  `config-schema.json` in that folder describe **v197, not v279**. Any "as swap's docs say"
  lookups must use the v279 documentation (GitHub at tag `v279`, or the `changelog/v279.md`
  and `README.md` shipped in the release tarball), not the stale local files.
- The local `config.yaml` was not modified by the upgrade (verified: still the pre-existing
  101-line config, models `embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`).
- llama-swap was not running during the swap; no restart was needed. The upgrade itself was
  never exercised against a live config — first real start happens in Task 2.
- UV environment skeleton created at the repo root (`pyproject.toml`, `uv.lock`, `.venv/`
  with CPython 3.14.9, no dependencies). First task needing Python deps adds them there.

---

## Task 2 — Audio models under swap

- **All three audio models work through swap** (pocket_tts CPU, qwen3_asr CPU,
  qwen3_tts GPU BF16): routing by model id verified live for `/v1/audio/speech` and
  `/v1/audio/transcriptions`. Artifacts in `tests/inference/audio/{tts,stt}/`.
- ⚠ **CUDA runtime libs are required by every CUDA-linked backend, and no system
  CUDA toolkit exists.** `audiocpp_server` needs them even for `--backend cpu`;
  `llama-server` needs them too (verified: it fails in a clean environment).
  Fix in place for audio models: `/mnt/AI/AI_Runtimes/cuda-libs/.venv` (uv venv with
  nvidia cu12 wheels: cublas, cuda-runtime, cufft, nccl, nvrtc, nvjitlink), referenced
  via `LD_LIBRARY_PATH` in each model's `env`. **Affects Task 4 and Task 5: the
  pre-existing LLM entries (`qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`,
  `embedding`) do not have this env yet — under a cleanly-started llama-swap they
  will fail to start until the same `LD_LIBRARY_PATH` is added to their entries.**
- **Config shape (in `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`):** new models
  `pocket_tts`, `qwen3_asr`, `qwen3_tts`; new persistent non-exclusive `Audio` group
  (CPU models coexist with the LLM and survive exclusive loads); `qwen3_tts` added to
  the `Exclusive` group (mutual eviction with the LLMs — a ~4 GiB GPU model cannot
  share the 16 GiB card with ~10-15 GiB LLMs). Layout: one audiocpp_server process
  per model (the runtime can host multiple models per process — tested — but swap's
  unit is the model entry).
- **Model-id convention:** swap model ids match the audiocpp family ids
  (`pocket_tts`, `qwen3_asr`, `qwen3_tts`), so request bodies need no rewriting and
  `useModelName` is unnecessary. Hermes (Task 4) can use these ids directly.
- **Deviation (user decision):** 2a uses the **full PocketTTS**
  (`pocket_tts` family, `pocket-tts-english-q8_0.gguf`), not the Small family that
  `docs/audio.cpp/models/pocket_tts.md` documents — the Small package is not on disk.
  Source of truth for it is `model_specs/pocket_tts.json`. The phase doc's pointer to
  `pocket_tts.md` is stale for this model.
- **audio.cpp is version 0.9.7** (server reports `backends: cpu,cuda`). The
  `model_specs/` folder on disk matches the installed server build — prefer it over
  upstream docs when in doubt.
- `tests/inference/audio/samples/voice_recording.wav` is 16.4 s mono 44.1 kHz;
  qwen3_asr accepted it without pre-resampling. Its transcript (for future
  regression eyeballing): "This is a test to see if the TTS model records perfectly
  my voice and understands what I'm saying. Do my pretty heavy Italian accent.
  Very good."
- llama-swap was run manually per test and stopped after; nothing is set up to start
  it persistently yet (systemd or otherwise). How swap gets started at boot is
  **not decided anywhere in phase 0** — Task 5 only checks the kill/start behavior
  from one place.
- **TTS voices are per-request selectable and listed** (all verified through swap):
  both TTS models take `voice` in the `/v1/audio/speech` body. pocket_tts: any of its
  25 packaged embeddings. qwen3_tts: full ICL clone quality with **only**
  `{"voice": "<name>"}` — the server injects the transcript from
  `voices/prompt_text` (`<name>|<transcript>` lines; created from the per-voice
  `.txt` files, which are now reference only). Adding a qwen voice = `<name>.wav`
  in the voices folder + a `prompt_text` line + the name in the swap config's
  `capabilities.voices` list. `GET /v1/audio/voices?model=<id>` is answered from
  swap config and does **not** start the model. **Affects Task 4**: Hermes TTS can
  offer voice choice by passing the field through; no separate wrapper needed.

---

## Task 3 — LLM entries: D12 collapse, CUDA env, thinking filters

- **All four LLM entries now carry the CUDA `LD_LIBRARY_PATH` env block** (same
  as the audio entries), and the three chat cmds carry `--reasoning-format
  deepseek`. Verified with swap started under `env -i`: `embedding` answers
  embeddings, `qwen-27B-Q2` answers chat. Artifacts in `tests/inference/llms/`.
- ⚠ **The D12 `chat_template_kwargs?: { enable_thinking: true }` filter is
  actively harmful — dropped (user decision).** Verified live on the installed
  build: an injected `enable_thinking: true` **overrides**
  `reasoning_effort: "none"` in the same request, on both Qwen and GLM
  (`none` alone → thinking off; `none` + injected kwarg → thinking on). Hermes
  cannot send `chat_template_kwargs`, so the filter would have made thinking
  impossible to turn off through swap. Both models' native template default is
  already thinking-on, so the filter was redundant even where not harmful.
  Request-side `chat_template_kwargs` still passes through when a client sends
  it. **Affects Task 5**: the two states are "no field → thinking on" and
  `reasoning_effort: "none"` → thinking off; Hermes's existing wire format
  already does this — never re-introduce a kwarg filter.
- ⚠ **`stripParams: "reasoning_effort"` (task 3e) dropped (user decision).**
  `reasoning_effort: "none"` is read from the request body by llama.cpp itself
  (`server-common.cpp:1089-1094`) and is the only thinking-off signal an OpenAI
  client has; swap rewrites the body **before** forwarding (v279 README), so
  stripping it would break thinking-off on every model. Never strip it.
- **swap v279 `filters` semantics verified live** (scratch echo upstream on a
  second swap instance): `setParams` with trailing `?` = set-if-undefined at the
  top-level key; a request carrying the key keeps its own value; omitted keys
  are injected; `reasoning_effort` forwards untouched. Evidence:
  `tests/inference/llms/t3-filter-forwarded-bodies.jsonl`.
- **No `capabilities` block on the LLM entries:** nothing in phase 0 queries it
  (unlike `/v1/audio/voices` for audio).
- **Vision routing is client-driven:** swap routes purely by the request's
  `model` value; `metadata.vision` is informational. Vision lands on
  `glm46v-vision` only if the request names it — **affects Task 5** (the Hermes
  provider wiring must name `glm46v-vision` for vision requests).
- **Second llama-swap instance pitfall (testing only):** a second instance
  with its own config allocates `${PORT}` from the same default range
  (`startPort` 5800) and collides with the main instance's ports. Set
  `startPort:` explicitly in scratch configs used for probing.
- **Graded `reasoning_effort` levels are accepted and ignored, not rejected**
  (verified live through swap on `qwen-27B-Q2`: `minimal`/`medium`/`xhigh`/`max`
  all → HTTP 200, thinking on). Hermes's wire set
  (`~/.hermes/hermes-agent/agent/reasoning_effort.py`,
  `OPENAI_COMPAT_WIRE_EFFORTS`) and its custom-profile emission
  (`build_api_kwargs_extras`: `"none"` when off, clamped graded level
  otherwise, `medium` filled when unset) are all safe against swap + llama.cpp
  as configured — the UI effort selector never errors; it just collapses to
  on/off. **Affects Task 5**: no wire adaptation needed when Hermes points
  directly at swap.
- **Upstream llama.cpp (post-2026-08-15) makes graded `reasoning_effort`
  template-driven** — not part of any phase-0 task; recorded because it
  qualifies D12's "two states" ceiling. Master now passes `reasoning_effort`
  into the chat template as a kwarg, publishes per-template levels
  (#31271) and answers rejected values with 400 (#32332); `"off"` joins
  `"none"` as disable. Verified in the GGUFs on disk: **Qwen3.8-27B's template
  implements graded effort** (`low`/`medium`/`xhigh` reasoning instructions,
  `high`→`xhigh`, raises on anything else — so Hermes `minimal`/`max` would
  400 there on a new build); **GLM-4.6V-Flash's template has no
  `reasoning_effort` at all** (`enable_thinking` only) — graded effort can
  never apply to it on any build. Our build (2026-08-10) predates all of it.
  **Affects any future llama.cpp upgrade**: re-verify Task 3's thinking
  checks; Task 3's swap config stays correct as-is (inject nothing, strip
  nothing — the server-side kwargs merge needs exactly that).
- llama-swap was again run manually per test and stopped after; nothing starts
  it persistently (unchanged from Task 2).

### Task 3 addendum — CUDA toolchain + runtime consolidation (user-directed, session of 2026-12-05)

- **Official CUDA 12.9 toolkit installed** via NVIDIA's ubuntu2404 apt repo
  (cuda-keyring + `cuda-toolkit-12-9`): nvcc at `/usr/local/cuda-12.9/bin`,
  `/usr/local/cuda` managed by alternatives. Chosen to exactly match the
  cuda-libs wheels (12.9) and stay within the driver's capability (580.119.02,
  CUDA 13.0-capable). **Driver untouched** — Pop's `nvidia-driver-580-open`
  remains the only driver; the toolkit meta-package pulls no driver packages.
- **`libnccl2` 2.32.7-1+cuda12.9 installed** from the same NVIDIA repo: it is
  not part of the toolkit and `audiocpp_server` hard-links `libnccl.so.2`
  (verified via ldd). Lands on the system default path — no config entry.
  llama-server itself needs only cudart/cublas (verified).
- **Runtime consolidated onto the toolkit (user decision):** all seven
  `LD_LIBRARY_PATH` env blocks in the swap config (4 LLM + 3 audio entries)
  now point at `/usr/local/cuda-12.9/lib64` — one canonical CUDA install, no
  duplicate lib copies, no version drift between build and runtime.
  Re-verified live through swap: embedding (768-dim), qwen-27B-Q2 chat
  (thinking default-on, `reasoning_effort:"none"` → off), pocket_tts
  (2.4 s wav). Artifacts: `tests/inference/llms/t3-*toolkit*.json`,
  `tests/inference/audio/tts/t3-toolkit-runtime-pocketspeech.wav`.
- **`cuda-libs` venv kept on disk as the revert path** (like
  `llama-swap.v197.bak`): remove it only after the llama.cpp rebuild and its
  checks pass. Revert = point the config's LD_LIBRARY_PATH lines back to the
  venv wheel dirs. Toolchain probing venv `cuda-build` was deleted same day.
- **Affects the upcoming llama.cpp upgrade (unblocked):** build toolchain is
  now `/usr/local/cuda-12.9` (nvcc 12.9.86); build against the same version
  the runtime serves. Task 2's "no system CUDA toolkit exists" finding is
  superseded from this point on.

---

## Task 3.5 — llama.cpp upgrade to b13019

- **llama.cpp is now release b13019** (`7f6ead10`, 2026-12-06), built with the official
  CUDA 12.9 toolkit in a versioned worktree `/mnt/AI/AI_Runtimes/llama.cpp-b13019/`
  (589/589 targets, zero errors, arch pinned to the GPU's 8.9). The four LLM entry
  `cmd` paths in the swap config point at its `build/bin/llama-server`; audio entries
  are untouched. **The old checkout and binary stay in place as the revert** — point
  the cmd paths back to `llama.cpp/build/bin/llama-server` and `git worktree remove`
  the new dir. System build tools `cmake`/`ninja-build` installed via apt.
- **Full Task 3 suite re-verified on the new build through swap**: embedding 768 dims;
  Qwen Q2 thinking default-on, `reasoning_effort:"none"` → off (MTP draft model loads);
  GLM both states; no think tags in `content`. The Task 3 filter design (inject
  nothing, strip nothing) needed zero changes. Artifacts:
  `tests/inference/llms/t3.5-b13019-*.json`.
- ⚠ **Graded `reasoning_effort` now works on Qwen3.8 and rejects out-of-vocabulary
  levels.** Verified live: `low` → 200 with template reasoning instructions applied;
  `minimal`/`max` → **400** ("not supported by the chat template, supported levels:
  xhigh (default), medium, low"). GLM-4.6V unchanged (on/off only). **Affects Task 5**:
  Hermes's custom profile declares the full OpenAI-compat ladder
  (`none,minimal,low,medium,high,xhigh,max`) — after wiring Hermes to swap directly,
  its effort selector can produce 400s on the Qwen models for `minimal`/`max`; if that
  matters, narrow the declared effort set in the Hermes provider config (client-side
  concern, no swap-side route).
- **`cuda-libs` venv deleted** (2026-12-05 session): its retention condition —
  the rebuild passing all checks — is met. The machine's single CUDA story is the
  official 12.9 toolkit: build via `/usr/local/cuda-12.9`, runtime via
  `LD_LIBRARY_PATH=/usr/local/cuda-12.9/lib64`, nccl from the system path
  (`libnccl2` apt package). No other CUDA copies remain.
- **Versioned-install pattern established for future models (Qwen 4):** build in a
  per-release worktree, switch by config path, keep the previous build as revert
  until the new one passes its checks.

---

## Task 4 — ComfyUI stays out of swap; the agent session owns its lifecycle

- **Decision (2026-12-06, user, correcting an earlier systemd proposal):** ComfyUI never
  becomes a swap model and gets **no supervisor**. It is not a request-routed model
  server, and "keep it alive" means alive-for-the-session: the agent session starts /
  stops / restarts it via comfy-mcp's `launch_comfyui` / `stop_comfyui` /
  `restart_comfyui`; the user starts it by hand (`~/.local/bin/comfyui`) for full-page
  UI work. No boot persistence, no crash-restart — dead-until-relaunched is accepted,
  because the agent is the visibility in the headless case.
- **Independently decisive:** comfy-cli/comfy-mcp cannot target a path-prefixed base URL
  (`/` rejected in the host charset, `comfy_cli/host_port.py`; llama-swap#1137 confirms
  upstream), so swap's `/comfyui/` endpoint is unusable from the agent's tools regardless.
- **A systemd unit was proposed and abandoned same day:** it answered keep-alive-across-
  boots, which nobody asked for. `~/.config/systemd/user/comfyui.service` was written but
  never enabled; deleted 2026-12-06 on approval. No comfy systemd unit exists.
- **Task 4 rewritten** as a decision record (no machine work); spec, design-intent,
  README and phase-1 brief updated to match.
- **Perch scope settled (same day, user; mechanism amended after a live check):** swap's
  panel + ComfyUI start / stop / restart buttons. Start spawns the user's own launcher —
  the `comfyui` command, i.e. `~/.local/bin/comfyui` on PATH — detached; stop is the
  venv comfy-cli's `comfy stop --port 8188` (identity-proofs and stops whatever holds
  :8188, covering perch-, agent- and manually-started sessions alike). Record-keeping
  correction: the launcher is a PATH shim, **not** a systemd setup — no comfy unit
  exists besides the abandoned proposal leftover. Explicitly rejected: perch as MCP
  client (agent-shaped value, two extra hops), perch as supervisor (buttons only,
  keeps nothing alive). Display details are phase-1 research.
- **OOM coordination decided (2026-12-06, user):** the guard lives in the generation
  scripts, not the agent and not perch. `run_workflow.py` / `run_batch.py`, guard once
  in shared `_common.py`: before submitting, `GET swap :8080/running`; if models are
  loaded, unload per id, poll ≤30 s, proceed regardless (fail-open). After — in a
  `finally` — `POST :8188/free {"unload_models": true, "free_memory": true}`.
  Local-host targets only; `--keep-llm` opts out. The swap **daemon** is never touched:
  models reload on the next request (native request-triggered load), so a local
  agent's brain pays one cold reload per render task and no agent cognition is added.
  Perch additionally gets a manual `/free` button (same day, user). Known ceilings:
  the comfy-mcp `run_workflow` tool bypasses the guard (DynamicVRAM slow-lane is the
  fallback); a render overlapping in-flight generation may break that one stream —
  recovers on retry. Implementation gated on phase-1 verifying the unload endpoint.

---

## Task 5 — Stop the Toolbox API

- **The Toolbox API is out of the inference path.** It was never auto-started (no
  systemd/cron/autostart existed — verified); its only start path, the manual `toolbox`
  shell command, is removed (`~/.local/bin/toolbox` shim deleted, bashrc alias removed).
  Revert: `Toolbox_API/scripts/install_toolbox_command.sh`. The repo and the Hermes
  plugin stay on disk as reference; plugin tools fail gracefully ("Toolbox API
  unreachable") — **inert, by design**.
- **New Hermes wiring (all 7 configs: default + creative/dev/graphic/researcher/
  vault-manager/ww-scriptwriter):** `providers.llama-swap` (modern `providers:` dict,
  `api: http://127.0.0.1:8080/v1`, chat_completions, `glm46v-vision` with
  `supports_vision: true` per Task 3's client-driven-vision note); legacy
  `custom_providers` emptied. TTS: new `swap-audio` plugin — both engines selectable in
  `hermes tools`/desktop menu; `tts.provider: pocket_tts` (CPU default, voice alba).
  STT: `stt.provider: qwen3_asr`.
- **`swap-audio` plugin** (`~/.hermes/plugins/swap-audio/`, symlinked into all 6
  profiles): PocketTTS + Qwen3TTS as TTSProviders (menu rows with live voice lists from
  swap's `/v1/audio/voices` — no model start), Qwen3ASR as TranscriptionProvider.
  Stdlib urllib only; `/health` liveness probe for `is_available()`.
- ⚠ **STT menu ceiling:** this Hermes version has **no picker row surface for plugin
  STT providers** (`_PLUGIN_ROW_BUILDERS` has no STT entry; plugin docs: "the picker
  category for STT is not yet shipped"). `qwen3_asr` is fully **functional** via
  `stt.provider` (verified through the real `transcribe_recording` dispatch) but will
  not appear as a row in `hermes tools` → STT until upstream ships the category.
  TTS plugin rows DO render (verified live: both swap engines listed as selectable).
- ⚠ **audiocpp ignores `response_format`** — every value (`mp3`/`wav`/`pcm`/`opus`)
  returns RIFF/WAVE 24 kHz mono (`audio/wav` content type). Consequence: the plugin
  writes honest `.wav` output paths (Hermes's `.ogg` repair only sniffs `.ogg`).
  **Affects any future consumer** of swap's `/v1/audio/speech`: name files `.wav`,
  or rely on Hermes's ffmpeg conversion for voice bubbles.
- ⚠ **audiocpp streaming is disabled as configured** (`stream_format: sse` → 400
  "requires a model configured with mode=streaming"). Hermes voice mode therefore
  synthesizes per-sentence whole-file (same behavior class as the old wrapper).
  No phase-0 fix — the CPU models are fast enough that it wasn't missed.
  **Superseded same day (see addendum below): streaming now works for pocket_tts.**
- ⚠ **Profiles don't see central plugins**: each profile scans only its own
  `plugins/` dir — a central-dir plugin must be **symlinked into each profile**
  (established pattern: `tts-toolbox-stream`, `toolbox` were symlinks). `hermes -p X
  plugins enable <name>` errors "only be enabled or disabled" until the symlink exists.
- **Toolbox plugin tools now inert** (require the dead :8000 API): `tts_synthesize`,
  `tts_audiobook`, `toolbox_generate_image`, `toolbox_comfy_run`,
  `toolbox_vision_describe`, the `toolbox` TTS streamer. ComfyUI work continues via
  comfy-mcp (unchanged, Task 4).
- **Chat TTS was already broken in 5 profiles before this task** — their
  `toolbox-pocket` pointed at a dead symlink (`tts-toolbox-stream/toolbox_tts.py`).
  Task 5's rewrite fixes them all; the dead plugin dir was left untouched (reference).
- **Revert path:** `Toolbox_API/backup/configs-pre-task5/` (7 configs + bashrc + shim);
  artifacts in `tests/inference/audio/tts/t5-plugin-*.wav`.
- Machine state: llama-swap started manually for the checks and left running (Task 6
  will stop/start it for the gate); GPU at baseline between checks.

### Task 5 addendum — pocket_tts streaming enabled (2026-12-07, user)

- **pocket_tts now launches with `--mode streaming`** in the swap config. The model spec
  always declared `modes: [offline, streaming]` — the Task 5 note "streaming disabled"
  was about our launch flags, not capability. A streaming-mode server **also still serves
  the offline whole-file endpoint** (verified live on a scratch instance), so one swap
  entry covers both.
- **Streaming wire (verified live through swap):** `POST /v1/audio/speech` with
  `stream_format: sse` → SSE `speech.audio.delta` events, base64 raw int16 mono PCM
  24 kHz, `speech.audio.done {ttft_ms}` + `[DONE]`. **llama-swap proxies chunk-by-chunk,
  no buffering**: 53 deltas, first at 0.43 s (cold), steady ~45 ms inter-chunk cadence,
  TTFT 111 ms on a warm model. This answers the open question — streaming through swap
  is the best experience and works.
- **`swap-audio` plugin**: `PocketTTS` sets `streams_pcm = True` / `stream_sample_rate
  = 24000` and overrides `stream()` to consume the SSE deltas. Hermes's
  `resolve_streaming_provider` picks it up as `_PluginPCMStreamer` (verified) — CLI/TUI
  voice mode, desktop read-aloud and gateway streaming audio all speak with ~0.1 s
  first-word latency instead of whole-sentence waits. Whole-file `synthesize()` is
  unchanged for the `text_to_speech` tool.
- `Qwen3TTS` keeps `streams_pcm = False` (its swap entry is still offline-mode); flip
  together with a `--mode streaming` in its swap cmd if ever wanted.
- Revert: remove `--mode streaming` from the pocket_tts cmd; the plugin degrades
  gracefully (stream 400 → per-sentence synthesize fallback).

---

## Task 6 — Confirm the whole plane from one place

**Phase 0 gate: PASSED (2026-12-07). All six tasks closed.**

- **One place verified:** `/v1/models` = exactly the 7 phase-0 models;
  `/running` = request-triggered loads only; `/api/performance` = per-device
  series (system, cpu:0–15, net:enp7s0, pci GPU).
- **Kill switch verified:** swap down → LLM (APIConnectionError), TTS and ASR
  (Connection refused) all dead; restart → `{"running":[]}`, zero children,
  first request lazily loads. Nothing eager.
- **ComfyUI independence is structural:** not in swap config/models/process tree
  (no `comfy`/`8188` references). It was NOT running during the check (only the
  idle comfy-mcp wrapper) — "unaffected" is proven by construction, not by
  observation of a live instance.
- **Menu ceilings (post-T5 findings, Hermes-side, out of perch scope per user):**
  desktop Settings → Voice uses a hardcoded provider list — plugin TTS/STT never
  appear there regardless of restarts. Working selection surfaces: CLI picker
  (`hermes tools`), gateway web dashboard (live schema), and
  `hermes config set tts.provider|stt.provider`. STT plugin rows do not exist
  anywhere in this Hermes version (no `_PLUGIN_ROW_BUILDERS` STT entry, no
  dynamic `stt.provider` options) — upstream gap, not fixable locally.
  Voices switch one-liner style: `tts.pocket_tts.voice` (alba|anna),
  `tts.qwen3_tts.voice` (bella|clara).
- Machine state: swap running on :8080 for phase 1.



