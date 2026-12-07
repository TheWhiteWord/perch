# Phase 0 tasks

Ordered. Each task ends with a check that fails if the task was not actually done.
Nothing here touches perch code.

**Every test artifact goes under `tests/inference/`.** The structure already exists:
`audio/{samples,outputs,tts,stt}`, `image/{output}`, `llms`. Use those folders; do not invent
new ones unless they are necessary for better organization.

---

## Task 1 — Upgrade llama-swap to v279+

**Do:** replace the v197 binary in `/mnt/AI/AI_Runtimes/llama-swap/`. Keep the old one as
`llama-swap.v197.bak` until the last task passes, then remove it.

**Check:** `./llama-swap --version` reports ≥ v279, and `strings llama-swap | grep -c comfyui`
is non-zero (it is 0 on v197).

**Revert:** move the backup back.

---

## Task 2 — Audio models under swap, one model at a time

**Rule for the whole task:** each model is set up by reading *its own* doc, implementing,
testing, and only moving to the next when that one is complete. Do not configure three
models from one reading.

| Order | Model | Doc |
|---|---|---|
| 2a | Pocket TTS | `docs/audio.cpp/models/pocket_tts.md` |
| 2b | Qwen3 ASR | `docs/audio.cpp/models/qwen3_asr.md` |
| 2c | Qwen3 TTS Base / CustomVoice | `docs/audio.cpp/models/qwen3_tts.md` |

The docs disagree on essentials — family names, how a voice is selected, which option block a
server entry needs. Any summary of them is wrong somewhere, so none is given here. Read the
doc for the model in front of you.

### 2a — Pocket TTS (CPU)

Read `pocket_tts.md`, then write the audio.cpp entry and its swap model from what it says.

**Test:** synthesize one sentence through swap. Write the wav to `tests/inference/audio/tts/`
and play it — it must say the sentence.
Sample file: `tests/inference/audio/samples/voice_recording.wav`

### 2b — Qwen3 ASR (CPU)

Read `qwen3_asr.md`, then write the entry from what it says.

**Test:** transcribe the recording in `tests/inference/audio/samples/` through swap. Save the
response to `tests/inference/audio/stt/` and read the text back.
Sample file: `tests/inference/audio/samples/voice_recording.wav`

### 2c — Qwen3 TTS Base / CustomVoice (GPU, BF16)

Read `qwen3_tts.md`, then write the entry from what it says. The existing bella reference files are in the folder `/mnt/AI/Models/GGUF/Qwen3-TTS-12Hz-1.7B-Base-GGUF/voices`.(`bella.wav` and `bella.txt`)

**Test:** synthesize with that voice through swap, write to `tests/inference/audio/tts/`,
listen.

### Only after all three work — decide the process layout

One audio.cpp process per backend, or one per model? **Test it:** start a second model on an
already-running server and see whether it responds without a restart. The runtime decides; no
guessing.

**Check for the whole task:**
1. `curl :8080/v1/models` lists every audio model.
2. Each sub-task's artifact exists under `tests/inference/audio/`.
3. A request through swap reaches audio.cpp at all — if the route does not exist, the config
   shape changes (see ⚠).

**Revert:** remove the entries; audio.cpp still runs standalone.

⚠ Open: whether swap routes `/v1/audio/speech` and `/v1/audio/transcriptions` to models, or
only OpenAI chat paths. **Test on v279 before writing config.**

---

## Task 3 — LLM entries: D12 collapse, CUDA env, thinking filters

The four LLM entries (`embedding`, `qwen-27B-Q2`, `qwen-27B-IQ4`, `glm46v-vision`) predate
everything this phase established. They have **no CUDA env** (so they cannot start in a clean
environment), no `--reasoning-format`, and no `filters` — which is where D12's whole thinking
policy now lives.

**Do:** three additive changes per entry, from `Toolbox_API/docs/stack-redesign.md` → D12:

1. The same `LD_LIBRARY_PATH` block the audio entries use.
2. `--reasoning-format deepseek` in each chat model's `cmd`.
3. `filters` carrying sampler constants and `chat_template_kwargs?: { enable_thinking: true }`
   — the `?` matters: it means "only if the request doesn't set it", so Hermes's
   `reasoning_effort: "none"` still wins.

Then rewrite the config's header comment, which currently says the opposite.

**Qwen and GLM differ only in their sampling.** Qwen publishes two rows (thinking on / off)
and a static filter can only be one of them — an accepted ceiling, not a bug. GLM publishes
one row for both states. Both still switch thinking on/off.

**Check:** each LLM starts in a clean environment and answers; a request with
`reasoning_effort: "none"` produces no reasoning content; a request that sets `temperature`
keeps its own value; `content` carries no `think` tags.

Full detail: `TASKS/T3-llm-entries-d12-filters.md`.

---

## Task 3.5 — llama.cpp upgrade to b13019

**Context:** user directive (2026-12-05 session): Qwen 4 is coming and needs current
llama.cpp; the Aug-10 build also predates template-driven `reasoning_effort`. The
official CUDA 12.9 toolkit is now installed and the runtime consolidated on it (see
`phase-0-notes.md` → Task 3 addendum).

**Do:** build release `b13019` against `/usr/local/cuda-12.9` in a versioned worktree
(`llama.cpp-b13019/`), verify standalone, switch the four LLM entry `cmd` paths in the
swap config, re-run the Task 3 suite plus the graded-effort ladder, then remove the
`cuda-libs` venv (revert path expired by success).

**Check:** every Task 3 behaviour still holds on the new binary; Qwen graded
`low`/`medium`/`xhigh` honored, `minimal`/`max` → 400; old build still intact as revert.

Full detail: `TASKS/T3.5-llamacpp-upgrade.md`.

---

## Task 4 — ComfyUI stays out of swap (decision only; no machine work)

**Decision (2026-12-06, user):** ComfyUI never becomes a swap model. It is not a
request-routed model server, and its lifecycle owner is **whoever needs it at that
moment**: the agent session starts / stops / restarts it via comfy-mcp's
`launch_comfyui` / `stop_comfyui` / `restart_comfyui`; you start it yourself with
`~/.local/bin/comfyui` when you want the full-page UI. No supervisor, no boot
persistence, no keep-alive — a crash means dead until the next start, accepted.
**The agent session is the supervisor; that is the point of the headless setup.**

Independently decisive: comfy-cli / comfy-mcp cannot target a base URL containing a
path (`/` is rejected in the host charset, `comfy_cli/host_port.py`), so swap's
`/comfyui/` endpoint would be unusable from the agent's tools regardless
(llama-swap#1137 upstream).

**Do:** nothing on the machine. No swap entry, no unit file, no perch code. The
existing MCP lifecycle tools and the launcher are the whole story.

**Check:** swap config has no ComfyUI entry; the trio and the launcher behave as today.

**Perch's scope:** swap's panel, plus ComfyUI start / stop / restart buttons (decision
2026-12-06, amended: reuse the user's own launcher). One server serves everyone — the
agent's trio, perch's buttons and the manual `comfyui` command all drive the same
process at `:8188`, and the web UI is always available there while it runs (no
headless/UI modes; "open UI" is a link, not a launch). Start spawns
`~/.local/bin/comfyui` detached, then — once the port answers — opens the native
window via the install's own `run_comfyui_desktop.sh --remote 127.0.0.1:8188` (a
pywebview view onto the running server; closing it leaves the server up, verified).
Stop is the
venv comfy-cli's `comfy stop --port 8188`,
which reaches any holder of :8188. No supervision: buttons only, perch keeps nothing
alive. What the row displays is phase-1 research.

**Revert:** n/a — nothing was changed.

**Open (next discussion):** VRAM / OOM coordination between ComfyUI and swap's LLMs —
unchanged by who owns the lifecycle.

---

## Task 5 — Stop the Toolbox API

**Do:** the API server at `/mnt/AI/Projects/Toolbox_API` stops being part of the inference
path. Nothing should start it. Do not delete the repo — it stays on disk as reference, along
with the Hermes plugin.

**Nothing about the new setup may be shaped by how the old one worked.** The plugin's
`:8000` provider, its TTS command wrapper, its image settings — all of that dies with the
server. Read Hermes's docs for the correct way to crate providers, reach models expose them in profiles and TTS, and wire it that way;
the result may look nothing like what the plugin does today.

1. **Stop and disable the Toolbox API server.**
2. **Delete the `Toolbox` custom provider** (`base_url: :8000`, `api_key: sk-local`,
   `discover_models: false`, nine model keys). Do not repoint it — those settings encode the
   old implementation. make sure is removed from all profiles. **Create a new provider** for swap, configured as Hermes's docs
   prescribe.
3. **TTS:** `tts.provider: toolbox-pocket` and its command wrapper both go through `:8000`.
   Replace with a native Hermes TTS path or a thin command provider that talks to swap —
   decide by testing which works, not by copying the wrapper. Is favourable the solution  to allow to also select the voices from hermes own interafce.
4. **The plugin stays installed but is inert** for anything that needed the API. Leave its
   `:8000` hardcodes broken rather than repointing them; they are reference. Note which tools
   no longer work.

**Check:** with the Toolbox API stopped, Hermes chat works; TTS works through whichever path
was chosen; `hermes` starts clean. `grep -i 8000 ~/.hermes/config.yaml` returns nothing for
inference.

**Revert:** restart the Toolbox API and restore `config.yaml` from the snapshot.

⚠ Snapshot `~/.hermes/config.yaml` before starting — this touches providers and TTS at once. Save is the toolbox repo for later reference.

---

## Task 6 — Confirm the whole plane from one place

**Do:** with only swap running, verify `/running`, `/api/performance` and `/v1/models`
describe every model server on the machine (LLM, TTS, ASR). ComfyUI is intentionally
outside this accounting — it is a systemd unit, not a swap model.

**Check:** kill swap → all inference dies with it. Start swap → nothing loads until
requested. A running ComfyUI (agent-started or manual) is unaffected by both.

**This is the gate for phase 1.**

---

## Scope note — LLM refactor

Task 3 covers everything about the LLMs that lives in swap: the CUDA env the audio task
exposed, `--reasoning-format`, and D12's `filters`. The rest of D12 is deletion, not work —
see "What D12 removes" in `specs/phase-0-stack.md`.
