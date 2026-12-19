# The inference plane — how this machine runs AI

Reference for perch development: what exists on this machine, how it is wired, and
the decisions behind it. Everything here was verified by execution during the
inference-plane work (completed 2026-12-07; request/response artifacts in
`tests/inference/`). Facts, not history — the phase-by-phase record lives in git.

Related docs: `docs/llama-swap-api.md` and `docs/comfyui-api.md` (verified API
references), `docs/design-intent.md` (what perch is), `docs/open/` (unresolved
items).

---

## llama-swap — the owner of every model server

One process owns starting, stopping and accounting for every request-routed model
server on this machine: LLM, TTS and ASR. Kill it and all inference is dead;
start it and nothing loads until a request asks for it (verified).

- **Binary:** v279 (`8c8589e`, built 2026-12-04), at
  `/mnt/AI/AI_Runtimes/llama-swap/llama-swap`. Config:
  `/mnt/AI/AI_Runtimes/llama-swap/config.yaml`. Serves `127.0.0.1:8080`.
- ⚠ **The source checkout in that folder is still v197** (carries local commits).
  Its on-disk `README.md`, `config.example.yaml` and `config-schema.json` describe
  v197, not v279. Doc and schema lookups must use v279's own material: the GitHub
  tag `v279` / release tarball, or swap's self-documentation MCP server
  (`GET /api/mcp`, header-based protocol).
- **Startup:** nothing starts swap persistently — no unit, no boot autostart.
  It is started on demand: from perch's Start button (user-initiated spawn,
  `task/integration-plan.md` → Stage 0 decisions) or by hand from a terminal.
  perch's own session autostart never starts it — perch boots as an observer
  and shows "unreachable" with Start enabled until asked. Nothing else on the
  machine starts a second swap: the Bella voice assistant is now a pure
  client of this plane (`http://127.0.0.1:8080/v1`, models configured in its
  `.env`).
- **Config quirks:** listen is a `-listen` flag only; the config's `server:` block
  is dead (harmless today — it coincides with the default `:8080`) — see
  `docs/open/inference/swap-config-dead-keys.md`. No profiles are defined
  (so `/api/profiles` is empty and `PUT /api/profiles/active` is unexercised).
  `routing.router.use` is `capacity`.
- **Per-model `metadata`** is an arbitrary map that swap exposes verbatim in
  `/v1/models` under `meta.llamaswap` (a custom `type` key is overwritten by
  swap's internal `"model"` — use a different key name). Every model entry
  carries an explicit `metadata.kind` — perch's authoritative chip-kind
  signal (`chat`, `vision`, `embedding`, `tts`, `asr`). Config changes
  apply without a restart: SIGHUP hot-reloads (verified live 2026-12-07 —
  service stays up, config re-read, the panel's SSE reconnects pick the
  new inventory up).

### The ten models

| Model id | Engine | Backend | vram (declared MiB) | Notes |
|---|---|---|---|---|
| `embedding` | llama.cpp | **CPU** (`--device none`) | 0 (no `capacities`) | zero VRAM (changed 2026-12-14 — was adaptive GPU/CPU); reloads in ~1 s |
| `qwen-35B-A3B` | llama.cpp | GPU ~15 GiB | 15500 | vision; thinking on/off only |
| `qwen-27B-Q2` | llama.cpp | GPU ~14 GiB | 14400 (measured 14399) | thinking on/off |
| `qwen-27B-IQ4` | llama.cpp | GPU | 14500 (unmeasured, Q2 tier) | thinking on/off |
| `glm46v-vision` | llama.cpp | GPU ~10.2 GiB | 10500 | vision; thinking on/off only |
| `Gemma-4-E2B` | llama.cpp | GPU ~2.7 GiB | 3100 (measured 2726; E2B per-layer embeddings on CPU) | small chat LLM for Bella; thinking on/off; ~167 t/s |
| `pocket_tts` | audio.cpp | **CPU** | 0 (no `capacities`) | `--mode streaming`; voice alba default |
| `qwen3_asr` | audio.cpp | **CPU** | 0 (no `capacities`) | plane default; ~2.2 s warm per ~5 s clip |
| `qwen3_asr_gpu` | audio.cpp | **GPU** | 1350 (measured ~1340) | realtime opt-in (Bella), selected by model id; 0.09-0.12 s warm; evict_cost 10, ~1 s reload; needs `--model-id` |
| `qwen3_tts` | audio.cpp | **GPU, BF16, streaming** | 4500 (measured 4296; evict_cost 100) | `--mode streaming` since 2026-12-15; SSE TTFT 31-38 ms; whole-file requests still served (audiobook-safe, verified live) |

- **Model-id convention:** swap ids match the audio.cpp family ids exactly,
  so request bodies need no rewriting and `useModelName` is unnecessary.
  One exception: `qwen3_asr_gpu` carries `--model-id qwen3_asr_gpu` so the
  upstream server advertises the same id (audiocpp validates the requested
  id against its own identity — without the flag it answers "unknown model
  id").
- **Process layout:** one child process per model entry (audio.cpp can host
  multiple models per process — tested — but swap's unit is the model entry).
- **CPU audio models are the point:** pocket_tts and qwen3_asr add zero VRAM

## CUDA runtime — one story

- **Official CUDA 12.9 toolkit** at `/usr/local/cuda-12.9` (nvcc 12.9.86),
  `/usr/local/cuda` managed by alternatives. Driver untouched: Pop's
  `nvidia-driver-580-open` 580.119.02 (CUDA 13.0-capable) remains the only driver.
- **Every model entry's `env` sets `LD_LIBRARY_PATH=/usr/local/cuda-12.9/lib64`.**
  CUDA-linked backends fail in a clean environment without it — including
  `audiocpp_server` running `--backend cpu` and `llama-server`.
- `libnccl2` 2.32.7-1+cuda12.9 from the system apt path (not part of the toolkit):
  `audiocpp_server` hard-links `libnccl.so.2`. `llama-server` needs only
  cudart/cublas.
- No other CUDA copies exist (the temporary `cuda-libs` venv was removed after
  consolidation was verified).

## llama.cpp

- **Release b13019** (`7f6ead10`, 2026-12-06), built against `/usr/local/cuda-12.9`
  in a versioned worktree `/mnt/AI/AI_Runtimes/llama.cpp-b13019/` (arch pinned to
  the GPU's 8.9). The four LLM entries' `cmd` point at its
  `build/bin/llama-server`. Build tools `cmake`/`ninja-build` installed via apt.
- The old checkout (`a52077c4`, 2026-08-10) stays at
  `/mnt/AI/AI_Runtimes/llama.cpp` as the revert path.
- **Versioned-install pattern for future models (e.g. Qwen 4):** build in a
  per-release worktree, switch by config path, keep the previous build as revert
  until the new one passes its checks.

## LLM thinking semantics — what the config enforces

The old policy layer (Toolbox API) is gone; what remains lives in the swap config
and the binaries:

- `--reasoning-format deepseek` on each chat model's `cmd`: `content` never
  carries think tags.
- **Two states, and they are enough:** no `reasoning_effort` field → thinking on
  (the templates' own default); `reasoning_effort: "none"` → thinking off.
  `reasoning_effort` is read from the request body by llama.cpp itself and is the
  only thinking-off signal an OpenAI client has.
- **Never inject `chat_template_kwargs` via swap filters.** An injected
  `enable_thinking: true` *overrides* `reasoning_effort: "none"` in the same
  request (verified live on Qwen and GLM) — it makes thinking impossible to turn
  off. The filter was dropped; do not re-introduce it.
- **Never strip `reasoning_effort`.** Swap rewrites the body before forwarding;
  stripping it breaks thinking-off on every model.
- Swap `filters` semantics (verified): `setParams` with a trailing `?` =
  set-if-undefined at the top-level key; requests carrying the key keep their own
  value. Evidence: `tests/inference/llms/t3-filter-forwarded-bodies.jsonl`.
- **Graded effort (b13019):** Qwen3.8-27B's template implements `low`/`medium`/
  `xhigh` (default xhigh); anything else → HTTP 400. GLM-4.6V-Flash's template
  has no `reasoning_effort` at all — on/off only, on any build. Hermes-side
  consequence: `docs/open/inference/hermes-effort-400.md`.
- **Vision routing is client-driven:** swap routes purely by the request's
  `model` value; vision requests must name `glm46v-vision` themselves.

## audio.cpp models

- **audio.cpp 0.9.7**, server binary
  `/mnt/AI/AI_Runtimes/audio.cpp/audiocpp_server` (backends: cpu, cuda).
- Per-model docs live in `docs/audio.cpp/models/` — read the doc for the model
  in front of you; the families disagree on essentials and any summary gets it
  wrong. The on-disk `model_specs/` folder matches the installed build — prefer
  it over upstream docs in doubt. (Known drift: `pocket_tts.md` documents the
  Small family; the installed model is the full PocketTTS — source of truth is
  `model_specs/pocket_tts.json`.)
- **pocket_tts** (CPU, must stay CPU-only): full PocketTTS, English q8_0,
  launched with `--mode streaming` — a streaming server also serves the offline
  whole-file endpoint, so one entry covers both. Streaming wire: SSE
  `speech.audio.delta` events, base64 raw int16 mono PCM 24 kHz; through swap the
  proxy is chunk-by-chunk (no buffering), TTFT ~111 ms warm.
- **qwen3_tts** (GPU, BF16 — Q8 was rejected as "too mechanical" by ear): ICL
  clone-quality speech with only `{"voice": "<name>"}` in the body; the server
  injects the transcript from `voices/prompt_text` (`<name>|<transcript>` lines).
  Adding a voice = `<name>.wav` in the model's `voices` folder + a `prompt_text`
  line + the name in the swap config's `capabilities.voices`.
- **qwen3_asr** (CPU): Qwen3-ASR 0.6B Q8 — chosen on measured WER 5.9% vs
  whisper's 14.7% on the user's accent.
- **Voices are per-request** in the `/v1/audio/speech` body;
  `GET /v1/audio/voices?model=<id>` is answered from swap config and does not
  start the model.
- Custom voice files live with their model under `/mnt/AI/Models/GGUF/` (our
  convention). Nothing may depend on the old Toolbox to resolve a voice.
- **Quirk:** audiocpp ignores `response_format` — every request returns RIFF/WAVE
  24 kHz mono (`audio/wav`). Name any output file `.wav`.

## ComfyUI — outside swap, by decision

- **ComfyUI 0.34.2**, Easy-Install portable at
  `/media/theww/AI/ComfyUI-Easy-Install/ComfyUI`, served on `127.0.0.1:8188` by
  the user's launcher `~/.local/bin/comfyui` (embedded python,
  `main.py --preview-method auto --fast-disk`).
- **Never a swap model.** It is not a request-routed server, and independently
  decisive: comfy-cli / comfy-mcp cannot target a path-prefixed base URL (`/` is
  rejected in the host charset, `comfy_cli/host_port.py`; upstream
  llama-swap#1137), so swap's `/comfyui/` endpoint would be unusable from the
  agent's tools regardless.
- **Lifecycle owner = whoever needs it at that moment.** The agent session via
  comfy-mcp's `launch_comfyui` / `stop_comfyui` / `restart_comfyui`; the user via
  the `comfyui` launcher (full-page UI); perch via its start / stop / restart
  buttons. **No supervisor, no boot persistence, no keep-alive** — a crash means
  dead until the next start, accepted. No systemd unit exists (one proposal was
  abandoned and deleted).
- **One server, no modes:** there is no headless-vs-UI distinction — the
  frontend is always served on the same `:8188` as the API. "Headless" just
  means nobody has the tab open. `run_comfyui_desktop.sh --remote 127.0.0.1:8188`
  is a pywebview view onto the running server; closing it leaves the server up.
  One shared lifecycle: an agent stop closes the user's tab too.
- **Stop mechanism (uniform):** the venv comfy-cli
  (`/home/davide/.local/share/comfy-mcp/bin/comfy`, `VIRTUAL_ENV` set to the
  embedded python) — `comfy stop --port 8188` identity-proofs and stops whatever
  holds `:8188`, covering perch-, agent- and manually-started sessions alike.
- **VRAM coordination with the LLMs (decided, not yet implemented):** the guard
  lives in the generation scripts, not in the agent and not in perch — see
  `docs/open/inference/oom-guard.md`.
- API reference: `docs/comfyui-api.md`.

## Hermes wiring

- **Provider:** `providers.llama-swap` in all 7 profile configs (default +
  creative / dev / graphic / researcher / vault-manager / ww-scriptwriter):
  modern `providers:` dict, `api: http://127.0.0.1:8080/v1`, chat_completions,
  `glm46v-vision` with `supports_vision: true`. Legacy `custom_providers`
  emptied.
- **TTS/STT:** the `swap-audio` plugin (`~/.hermes/plugins/swap-audio/`,
  symlinked into every profile) — PocketTTS (streaming PCM) and Qwen3TTS as
  TTS providers with live voice lists from swap's `/v1/audio/voices`; Qwen3ASR
  as transcription provider. Stdlib urllib only; `/health` liveness probe.
  Defaults: `tts.provider: pocket_tts` (voice alba), `stt.provider: qwen3_asr`.
  Voice switching: `tts.pocket_tts.voice` (alba|anna),
  `tts.qwen3_tts.voice` (bella|clara).
- **Hermes plugin pattern:** profiles scan only their own `plugins/` dir — a
  central-dir plugin must be symlinked into each profile.
- **Known ceilings (Hermes-side, not fixable locally):** no picker-row surface
  for plugin STT providers in this version (upstream gap — `qwen3_asr` works
  via `stt.provider` but never appears as a menu row); the desktop
  Settings → Voice dialog uses a hardcoded provider list — plugin engines never
  appear there. Working selection surfaces: CLI picker (`hermes tools`), the
  gateway web dashboard, and `hermes config set`.

## Toolbox API — retired, kept as reference

`/mnt/AI/Projects/Toolbox_API` is the previous attempt (supervisor-shaped —
welded API proxy, policy layer, TTS wrapper; the mistake perch exists to
correct). The API server is out of the inference path:

- Nothing starts it (no unit/cron/autostart ever existed; the manual `toolbox`
  shell command was removed).
- The repo and the Hermes `toolbox` plugin stay on disk as reference only. The
  plugin's API-dependent tools (`tts_synthesize`, `tts_audiobook`,
  `toolbox_generate_image`, `toolbox_comfy_run`, `toolbox_vision_describe`, the
  TTS streamer) fail gracefully ("Toolbox API unreachable") — inert by design;
  their `:8000` hardcodes are deliberately left broken.
- Revert path if ever needed: `Toolbox_API/scripts/install_toolbox_command.sh`
  and the pre-rewire snapshot in `Toolbox_API/backup/configs-pre-task5/`.

## Leftovers on disk (revert paths and expired ones)

| Item | Location | Status |
|---|---|---|
| `llama-swap.v197.bak` | `/mnt/AI/AI_Runtimes/llama-swap/` | removal condition (all checks passed) met — still present, safe to delete |
| old llama.cpp build | `/mnt/AI/AI_Runtimes/llama.cpp` | kept as revert for the b13019 switch |
| b13019 worktree | `/mnt/AI/AI_Runtimes/llama.cpp-b13019/` | current LLM backend |
| Toolbox pre-rewire backup | `Toolbox_API/backup/configs-pre-task5/` | reference |
