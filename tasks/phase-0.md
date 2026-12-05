# Phase 0 tasks

Ordered. Each task ends with a check that fails if the task was not actually done.
Nothing here touches perch code.

**Every test artifact goes under `tests/inference/`.** The structure already exists:
`audio/{samples,outputs,tts,stt}`, `image/{output}`, `llms`. Use those folders; do not invent
new ones.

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
testing, and only then moving to the next. Do not configure three models from one reading.

| Model | Doc |
|---|---|
| Pocket TTS | `docs/audio.cpp/models/pocket_tts.md` |
| Qwen3 ASR | `docs/audio.cpp/models/qwen3_asr.md` |
| Qwen3 TTS Base / CustomVoice | `docs/audio.cpp/models/qwen3_tts.md` |

The three disagree on essentials, so carrying one reading into the next produces a wrong
config. Read each.

### 2a — Pocket TTS (CPU)

Read `pocket_tts.md`. Family is `pocket_tts_small`. Voice is `--voice-id alba` (the packaged
embedding shipped beside the GGUF) or `--voice-ref` for cloning. Backend CPU.

**Test:** synthesize one sentence through swap, write the wav to `tests/inference/audio/tts/`.
Play it; it must say the sentence.

### 2b — Qwen3 ASR (CPU)

Read `qwen3_asr.md`. Default `audio_chunk_mode=auto`. Server entries take
`default_request_options` (not `session_options`) for things like `language`.

**Test:** transcribe the recording in `tests/inference/audio/samples/` through swap, save the
response to `tests/inference/audio/stt/`, and read the text back.

### 2c — Qwen3 TTS Base (GPU, BF16)

Read `qwen3_tts.md`. Base is the clone path: `--voice-ref` plus `--reference-text`, unless
`x_vector_only_mode=true`. The bella reference already exists at
`/mnt/AI/AI_Runtimes/audio.cpp/voice-library/` (`bella.wav` + `prompt_text`).

**Test:** clone bella through swap, write to `tests/inference/audio/tts/`, listen.

### Only after all three work — decide the process layout

One audio.cpp process per backend (GPU: Qwen TTS; CPU: Pocket + ASR), or one per model?
**Test it:** start a second model on an already-running server and see whether it responds
without a restart. Whatever the docs and the runtime actually do decides; no guessing.

**Check for the whole task:**
1. `curl :8080/v1/models` lists every audio model.
2. Each sub-task's artifact exists under `tests/inference/audio/`.
3. A request through swap reaches audio.cpp at all — if the route does not exist, the config
   shape changes (see ⚠).

**Revert:** remove the entries; audio.cpp still runs standalone.

⚠ Open: whether swap routes `/v1/audio/speech` and `/v1/audio/transcriptions` to models, or
only OpenAI chat paths. **Test on v279 before writing config.**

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

## Task 4 — Stop the Toolbox API

**Do:** the API server at `/mnt/AI/Projects/Toolbox_API` stops being part of the inference
path. Nothing should start it. Do not delete the repo — it stays on disk as reference, along
with the Hermes plugin.

**Nothing about the new setup may be shaped by how the old one worked.** The plugin's
`:8000` provider, its TTS command wrapper, its image settings — all of that dies with the
server. Read Hermes's docs for the correct way to reach models and TTS, and wire it that way;
the result may look nothing like what the plugin does today.

1. **Stop and disable the Toolbox API server.**
2. **Delete the `Toolbox` custom provider** (`base_url: :8000`, `api_key: sk-local`,
   `discover_models: false`, nine model keys). Do not repoint it — those settings encode the
   old implementation. **Create a new provider** for swap, configured as Hermes's docs
   prescribe.
3. **TTS:** `tts.provider: toolbox-pocket` and its command wrapper both go through `:8000`.
   Replace with a native Hermes TTS path or a thin command provider that talks to swap —
   decide by testing which works, not by copying the wrapper.
4. **The plugin stays installed but is inert** for anything that needed the API. Leave its
   `:8000` hardcodes broken rather than repointing them; they are reference. Note which tools
   no longer work.

**Check:** with the Toolbox API stopped, Hermes chat works; TTS works through whichever path
was chosen; `hermes` starts clean. `grep -i 8000 ~/.hermes/config.yaml` returns nothing for
inference.

**Revert:** restart the Toolbox API and restore `config.yaml` from the snapshot.

⚠ Snapshot `~/.hermes/config.yaml` before starting — this touches providers and TTS at once.

---

## Task 5 — Confirm the whole plane from one place

**Do:** with only swap running, verify `/running`, `/api/performance` and `/v1/models`
describe every process on the machine.

**Check:** kill swap → everything dies with it. Start swap → nothing loads until requested.

**This is the gate for phase 1.**
