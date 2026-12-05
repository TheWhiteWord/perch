# Phase 0 tasks

Ordered. Each task ends with a check that fails if the task was not actually done.
Nothing here touches perch code.

---

## Task 1 — Upgrade llama-swap to v279+

**Do:** replace the v197 binary in `/mnt/AI/AI_Runtimes/llama-swap/`. Keep the old one as
`llama-swap.v197.bak` until the last task passes, than remove it.

**Check:** `./llama-swap --version` reports ≥ v279, and `strings llama-swap | grep -c comfyui`
is non-zero (it is 0 on v197).

**Revert:** move the backup back.

---

## Task 2 — Move audio.cpp models under swap

**Voice references are files on disk, not app state.** This is what makes the new setup
independent: a custom voice is a `.wav` + its transcript sitting in the GGUF folder
audio.cpp already reads. Nothing else knows about it.

**Files needed for a Qwen clone voice** (from `model_specs/qwen3_tts.json`):

| Request option | Required | Note |
|---|---|---|
| `voice_ref` (audio path) | yes | the reference `.wav` |
| `reference_text` | yes, unless `x_vector_only_mode: true` | transcript of that wav |
| `x_vector_only_mode` | no | skips `reference_text` at some cost in fidelity |
| `voice_id` | no | *built-in* presets from the CustomVoice checkpoint — not custom voices |

Pocket's voices are `.safetensors` speaker embeddings, not wavs. On disk today:
`PocketTTS-GGUF/english/embeddings/*.safetensors` — 26 named voices including `alba`
(the packaged default). Selected by `voice_id`.

**Do:** two audio.cpp servers, one per backend, each holding its models in one process.

- **GPU** (`backend: cuda`, `threads: 4`, `max_loaded_models: 1`):
  `qwen3-clone` — family `qwen3_tts`, task `tts`, mode `offline`,
  `/mnt/AI/Models/GGUF/Qwen3-TTS-12Hz-1.7B-Base-GGUF/qwen3-tts-12hz-1.7b-base-bf16.gguf`
- **CPU** (`backend: cpu`, `threads: 8`, `max_loaded_models: 1`):
  `pocket-stream` / `pocket` — family `pocket_tts`, modes `streaming` / `offline`,
  `/mnt/AI/Models/GGUF/PocketTTS-GGUF/english/pocket-tts-english-q8_0.gguf`
  `qwen3-asr` / `qwen3-asr-stream` — family `qwen3_asr`, modes `offline` / `streaming`,
  `/mnt/AI/Models/GGUF/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf`

Binary: `/mnt/AI/AI_Runtimes/audio.cpp/audiocpp_server`. Server-level `voice_dir`
names a directory of voice references; the current bella files are in
`/mnt/AI/AI_Runtimes/audio.cpp/voice-library/` (`bella.wav` + `prompt_text`).

**Where a voice lives.** The voice belongs beside the model it clones, so the setup survives
the Toolbox disappearing:

```
/mnt/AI/Models/GGUF/Qwen3-TTS-12Hz-1.7B-Base-GGUF/voices/bella.wav
/mnt/AI/Models/GGUF/Qwen3-TTS-12Hz-1.7B-Base-GGUF/voices/bella.txt   ← reference_text
```

`voice_dir` then points at the model's `voices/` directory. Creating *new* voices — the
recording, the transcript, any VoiceDesign work — is the Toolbox plugin's job and later
perhaps an app's. perch consumes what is on disk and nothing more.

**Check:**
1. `curl :8080/v1/models` lists all five model ids.
2. **One audio.cpp process serves several models.** Load one, request another on the same
   server: it responds without a restart. (No A/B test ever placed two models in one
   process — this shape is unproven until you run it.)
3. A request through swap reaches audio.cpp and returns audio — i.e. swap routes the audio
   path at all. If it does not, the config shape changes (see ⚠ below).
4. A cloned voice served from the model's own `voices/` directory produces speech — proving
   the voice is independent of any app.

**Revert:** remove the entries; both servers still run standalone.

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
4. **The plugin stays installed but is now inert** for anything that needed the API. Its TTS
   command wrapper and comfy calls hardcode `:8000`. Leave them broken rather than repointing
   them; they are reference, and repointing would carry the old assumptions forward. Note
   which tools no longer work.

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
