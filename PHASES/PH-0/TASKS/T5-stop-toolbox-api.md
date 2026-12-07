# Task 5 — Stop the Toolbox API

**Source:** `PHASES/PH-0/phase-0.md` → Task 5; `specs/phase-0-stack.md` (D12 removal table,
constraints); `specs/directives.md`.
**Carry-overs read:** `phase-0-notes.md` — Task 3 (never re-introduce kwarg filters; never strip
`reasoning_effort`; vision is client-driven, name `glm46v-vision`), Task 3.5 (graded effort now
honored on Qwen, `minimal`/`max` → 400; note "Affects Task 5" for effort narrowing).

## Objective

The API server at `/mnt/AI/Projects/Toolbox_API` stops being part of the inference path. Nothing
starts it; the repo and the Hermes plugin stay on disk as reference. Hermes's inference and TTS
are re-wired the way Hermes's own docs prescribe — a `providers:` dict entry pointing at
llama-swap `:8080` for chat, and (per user decision) the native `openai` TTS provider pointing at
swap's `/v1/audio/speech` for `pocket_tts` — not by copying the old wrapper.

## Verified before starting (contradictions / stale assumptions)

- **The Toolbox API is not running and nothing auto-starts it** — no systemd unit, no cron, no
  XDG autostart. It runs only via the manual `toolbox` command
  (`~/.local/bin/toolbox` → `Toolbox_API/scripts/toolbox_launcher.sh`), which starts BOTH the
  API and llama-swap. Task item 1 is therefore mostly declarative: remove the command so nothing
  CAN start it (user-approved).
- **Stale spec line:** `phase-0-stack.md` says "Hermes currently reaches inference through …
  Toolbox". False in every profile: the `Toolbox` entry is configured-but-inactive; all seven
  configs' main models are cloud (Mistral/Nous). The task stands regardless — the entry must be
  deleted, not repointed.
- **Chat TTS is already broken in 5/6 profiles** — `creative`, `dev`, `graphic`, `researcher`,
  `vault-manager` point `toolbox-pocket` at
  `~/.hermes/plugins/tts-toolbox-stream/toolbox_tts.py`, a **dead symlink** (target dir no
  longer exists). Only `default` and `ww-scriptwriter` point at the live `command_wrapper.py`.
  Task 5 replaces TTS everywhere, which fixes this.
- **Toolbox plugin tools (all :8000-dependent, all go inert):** `tts_synthesize`,
  `tts_audiobook`, `toolbox_generate_image`, `toolbox_comfy_run`, `toolbox_vision_describe`,
  and the `toolbox` streaming provider (its `available()` already fails closed when the API is
  down). ComfyUI tooling keeps its own live path (comfy-mcp trio) — unaffected.
- **`hermes config set` refuses unknown nested keys without `--force`** (probed live);
  `hermes -p <profile> config …` addresses each profile. Snapshots are taken regardless —
  task requires it.

## Decisions update (2026-12-07, user — supersedes part of Q4)

- **Both TTS engines + ASR must be selectable in the Hermes menu UI.** The native
  openai-provider path exposes exactly one engine via config, so the mechanism is now a
  **small Hermes plugin (`swap-audio`)**: `PocketTTS` and `Qwen3TTS` register as
  TTSProviders (menu rows + voice selection via `tts.<name>.voice`, voices listed live from
  swap's `/v1/audio/voices`), `Qwen3ASR` registers as a TranscriptionProvider. The
  earlier native-openai wiring was reverted; one mechanism, not two.

## User decisions (2026-12-07, recorded)

1. **Scope:** remove Toolbox everywhere; wire the new swap provider + TTS in **all 7 configs**
   (default + creative, dev, graphic, researcher, vault-manager, ww-scriptwriter).
2. **`toolbox` command:** **remove** the bashrc alias and the `~/.local/bin/toolbox` shim.
   Revert: re-run `Toolbox_API/scripts/install_toolbox_command.sh`.
3. **Chat TTS engine:** **pocket_tts (CPU)** through swap — zero VRAM pressure, 25 packaged
   voices, never evicts an LLM. (qwen3_tts BF16 available by id for special requests.)
4. **TTS mechanism:** **native Hermes `openai` provider → swap** (`tts.openai.base_url` +
   `tts.openai.model: pocket_tts`, voice from `tts.openai.voice`), decided by live testing
   first; command-provider fallback only if the native path fails.

## Wiring (as Hermes docs prescribe)

- **Provider entry (`providers.llama-swap`):** modern `providers:` dict (not legacy
  `custom_providers`), `api: http://127.0.0.1:8080/v1`, `api_key: sk-local` placeholder
  (swap needs no key; a named entry requires one — verified pattern), `transport:
  chat_completions`, `discover_models: false`, `models:` mapping carrying the four phase-0
  model ids. `glm46v-vision` gets `supports_vision: true` (per Task 3 note: vision routing is
  client-driven, the request must name the model).
- **TTS (`tts:`):** `provider: openai`, `openai.base_url: http://127.0.0.1:8080/v1`,
  `openai.model: pocket_tts`, `openai.voice: <one of the 25>`. The old `toolbox-pocket`
  command provider, `tts.streaming.provider: toolbox`, and the streamer's `:8000` pin all go.
- **STT stays as-is** (`local`) — phase-0 scope does not move ASR into Hermes.
- **No filters/kwarg changes** on the LLM side — Task 3 settled "inject nothing, strip
  nothing"; this task adds zero request transformation.

## Checklist

- [x] Task doc written, decisions recorded above
- [x] Snapshots: `~/.hermes/config.yaml` + all 6 profile configs →
      `Toolbox_API/backup/configs-pre-task5/` (+ bashrc + toolbox shim)
- [x] Live-test the native TTS path BEFORE wiring: swap up → `/v1/audio/speech`
      synthesis verified (audiocpp ignores `response_format`, always returns RIFF/WAVE —
      recorded ceiling; the plugin writes honest `.wav` paths)
- [x] LLM provider: `Toolbox` custom_providers entry deleted from all 7 configs
      (`custom_providers: []`); `providers.llama-swap` added to all 7 (api :8080/v1,
      chat_completions, `glm46v-vision` with `supports_vision: true`)
- [x] TTS: `swap-audio` plugin (`~/.hermes/plugins/swap-audio/`, symlinked into all 6
      profiles, enabled everywhere) — PocketTTS + Qwen3TTS as selectable menu rows;
      `tts.provider: pocket_tts`, `tts.pocket_tts.voice: alba` default; old
      toolbox-pocket command provider + `tts.streaming.provider: toolbox` removed
- [x] STT: `stt.provider: qwen3_asr` (+ `language: en`) in all 7; verified through the
      real voice-message dispatch (`transcribe_recording` → exact transcript)
- [x] `tts_toolbox:` / `toolbox_images:` blocks: no `:8000` keys ever present in them
      (output dirs only — verified by grep); blocks left as inert metadata
- [x] Remove `toolbox` command: `~/.local/bin/toolbox` shim deleted, bashrc alias removed
- [x] Nothing can start the API: no systemd/cron/autostart (verified); manual path removed
- [x] Plugin stays installed but inert; `:8000` hardcodes left broken on purpose;
      live-verified graceful failure ("Toolbox API unreachable")
- [x] Live checks (swap running, API down):
      - default: `hermes chat --provider llama-swap -m qwen-27B-Q2` → exact-answer test passed
      - profiles: creative (Q2) + ww-scriptwriter (IQ4) exact-answer tests passed
      - `text_to_speech` → honest `.wav` through pocket_tts (played; artifacts saved)
      - `grep -i 8000` across all 7 configs: only `proactive_prune_min_result_chars: 8000`
        (unrelated) — no inference `:8000` anywhere
      - `hermes doctor`: 82 ✓, 0 ✗, tts healthy
- [x] Note which plugin tools no longer work (final brief + notes file)
- [x] Update `PHASES/PH-0/phase-0-notes.md` under Task 5
- [x] Final Brief appended below
- [x] Committed (05cb86b)

## Revert

Restore `~/.hermes/config.yaml` (and profile configs) from
`Toolbox_API/backup/configs-pre-task5/`; re-run `Toolbox_API/scripts/install_toolbox_command.sh`;
restart the API via `run_toolbox_api.sh`. The plugin needs no reinstall (never removed).
Disable `swap-audio` in each profile with `hermes -p <name> plugins disable swap-audio`
(or plain `hermes plugins disable swap-audio` for default) if the new TTS/STT path is
ever unwanted.

## Final Brief

The Toolbox API is out of the inference path, and Hermes talks to llama-swap directly —
chat, both TTS engines and ASR — with every swap model selectable in Hermes's own menus.

- **API stopped for good:** nothing auto-started it (verified); the only manual start
  (`toolbox` command) is removed. Repo + Hermes plugin stay as reference. Plugin
  tools that needed `:8000` now fail with a clear unreachable error — verified live.
- **Chat:** `providers.llama-swap` in all 7 configs (modern `providers:` dict; four
  phase-0 model ids; `glm46v-vision` flagged `supports_vision: true` per Task 3).
  Live-verified: exact-answer chats on default (qwen-27B-Q2), creative (Q2) and
  ww-scriptwriter (IQ4). `custom_providers` emptied everywhere.
- **TTS — your menu requirement, delivered:** new `swap-audio` plugin registers
  **PocketTTS (swap · CPU)** and **Qwen3 TTS clone (swap · GPU)** as rows in
  `hermes tools` → Text-to-Speech and the desktop Toolsets panel (both verified listed).
  Voice is per-engine in config (`tts.pocket_tts.voice` / `tts.qwen3_tts.voice`; the
  plugin also lists live voices from swap). Default: `pocket_tts` / alba. Live-verified:
  synthesis through the actual `text_to_speech` tool in a chat session → honest `.wav`
  (the plugin fixes audiocpp's always-WAV quirk), played; artifacts
  `tests/inference/audio/tts/t5-plugin-{pocket-alba,qwen3-bella}.wav`.
- **ASR:** `stt.provider: qwen3_asr` in all 7. Verified through the real voice-message
  dispatch chain (`transcribe_recording` → exact transcript of the sample).
  ⚠ Ceiling: this Hermes build has **no STT picker-row surface for plugins** — the
  selection lives in `stt.provider` config (documented; upstream "not yet shipped").
- **Removed:** Toolbox `custom_providers` entry (all 7), `toolbox-pocket` command
  provider + `tts.streaming.provider: toolbox` pin (all 7 — this also fixes the 5
  profiles whose TTS was already broken on a dead symlink), `toolbox` shell command.
- **Checks:** `grep -i 8000` across all 7 configs → only the unrelated
  `proactive_prune_min_result_chars: 8000`; `hermes doctor` → 82 ✓, 0 ✗, tts healthy;
  Toolbox tools inert-verified. Effort ladder + never-strip-`reasoning_effort`
  ceilings from Tasks 3/3.5 carried into the notes unchanged.
- **Machine state:** llama-swap left running for Task 6's kill/start gate; ComfyUI
  untouched (Task 4 scope).

## Notes / accepted ceilings (from carried-over findings)

- **Effort ladder:** the `custom` profile declares the full OpenAI-compat set
  (`none,minimal,low,medium,high,xhigh,max`); on Qwen b13019 `minimal`/`max` → 400 with the
  template's own message. No config knob exists to narrow it per-endpoint; Hermes's rejection
  ladder handles it. Recorded, not fixed here.
- **`embedding`** stays in the provider's `models` map (reachable by id) but is not a picker
  candidate for chat; nothing in this task routes to it.
- **STT:** `stt.provider: local` (faster-whisper) is out of phase-0 scope; swap's `qwen3_asr`
  is reachable by direct HTTP for whoever wants it later.
