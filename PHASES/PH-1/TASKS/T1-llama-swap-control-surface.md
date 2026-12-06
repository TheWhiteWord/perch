# Task 1 — llama-swap: the control surface (live API survey)

**Source:** `PHASES/PH-1/phase-1-research.md` → §A
**Related specs:** `specs/directives.md`, `docs/design-intent.md`

## Objective

Enumerate every endpoint llama-swap **v279** exposes (from its own `/ui` assets and embedded
help text — the on-disk v197 checkout is stale, see phase-0 notes → Task 1), then **call each
one against the live instance** on this machine. For each: exact request, response shape,
status codes, absent/error behaviour, and a verdict — **panel-relevant or noise**.

Answers the brief's five critical unknowns. Evidence is the transcript, not a doc quote.

**Deliverable:** `research/llama-swap-api.md` — readable, essential, transcript-backed; it
feeds the UI spec later.

## Preconditions and environment notes

- [x] Phase-0 gate status checked and recorded: Task 5 (Toolbox API stop) and Task 6
      (gate) are **not done** — Hermes still points at `:8000`, no swap unit exists.
      Does not block this survey: §A needs only a live v279 instance, and phase 0's
      established practice is to start swap manually per test and stop it after.
      Flagged as a deviation in the research file.
- [x] v279 binary confirmed (`--version` → v279, 8c8589e); config: 7 models
      (4 LLM + 3 audio), groups: persistent `embedding` + `Audio`, exclusive LLM/TTS group.
- [x] Documentation source fixed: v279 README extracted from the release tarball
      (`/tmp`), embedded help text in the binary, live `/ui` assets. The v197 checkout
      on disk is reference only.

## Method

- Live instance: start `llama-swap` manually with the production config
  (`/mnt/AI/AI_Runtimes/llama-swap/config.yaml`, `:8080`), stop it at the end.
- Destructive/error-path probes (failing `cmd`, malformed requests) run on a **scratch
  instance** with a minimal config and an **explicit `startPort`** (phase-0 pitfall:
  the default port range collides with the main instance).
- Every call recorded: method, path, body, status, response (trimmed to essentials,
  full for small payloads).
- Cheap models first (`embedding`, `pocket_tts` CPU); one real GPU load (`qwen-27B-Q2`)
  for VRAM-in-child, /running-during-load and in-flight pause questions.

## Endpoint inventory (from v279 /ui + binary help text — verify each live)

Enumeration sources used: binary strings/help text, the UI bundle, and — decisively —
v279's own source read live through `/api/mcp` → `code__read` (`internal/server/server.go`).
That MCP is itself a survey finding (see research file, deviation 5).

- [x] `GET /ui` — 308 → `/ui/`; Svelte PWA (models, activity, performance, hardware, logs,
      playground, settings, help). Verdict: perch must not replicate; "open swap UI" link fits.
- [x] `GET /running` — `{model,state(starting|ready),cmd,proxy,ttl,name,description}`;
      empty `[]` when idle. Enough for a row: yes.
- [x] `GET /v1/models` — includes `status.value` (`unloaded`/`loaded`) + config metadata
      (family, quant, vision, mtp; capabilities for audio). Yes.
- [x] `GET /api/profiles` → `{"active":null,"profiles":[]}`; `PUT /api/profiles/active`
      documented only (no profiles on this box). Noise here.
- [x] `GET /api/performance` — devices (system, 16 cpus, net, GPU `pci:…`), series with
      `t[]/v[]`, 5 s cadence, ~1 h retention, `?after=` cursor; GPU series present only while
      a model is loaded (`waitingForModel:["nvidia-smi"]` when idle).
- [x] `GET /metrics` — Prometheus `llamaswap_*` incl. `llamaswap_gpu_*`; redundant with
      /api/performance. Noise.
- [x] `GET /api/metrics/activity`, `GET /api/metrics/stats` — per-request rows (task,
      status, tokens, duration, capture_id, error_msg); stats totals. Relevant.
- [x] `GET /health` → `OK`.
- [x] `POST /api/models/unload` (`{"msg":"ok"}`) and `/api/models/unload/:id` (plain `OK`) —
      fast/non-blocking; both fine when idle; **persistent `embedding` NOT spared**.
- [x] `POST /api/models/pause`, `POST /api/models/resume` — pause unloads all + rejects
      (503); in-flight streams get a 503 "server is shutting down" frame then close.
- [x] `GET /logs` (tail), `/logs/stream[?no-history]`, `/api/events/logs?stream=…` —
      the only "why a model failed" surface.
- [x] `GET /api/events` (SSE) — 7 message types (modelStatus/inflight/logData/activity/
      uiConfig/profileChanged/pauseChanged); richer than /running (readySince, uptimeMs).
- [x] `GET /v1/audio/voices?model=` — 200 from config, no model start (re-verified).
- [x] Proxied inference paths — `/v1/audio/speech` re-verified live (wav);
      `/v1/audio/transcriptions` stands on phase-0 Task 2 evidence; full model-dispatched
      route list captured from source.
- [x] "Load without a request": **`GET /props?model=<id>` starts the model**; with
      `&autoload=false` → explicit 409, no start. Preload button is possible.
- [x] Unknown paths / unknown model ids — swap-side errors all carry
      `{"src":"llama-swap","error":{…}}` (404/409/500/503 shapes recorded).
- [x] `/comfyui/` (and `/audiocpp/`) — excluded with evidence; not deep-surveyed.

## Critical unknowns (from the brief)

- [x] 1. Non-chat routing — yes (speech re-verified live; transcriptions per Task 2).
- [x] 2. Load without request — yes: `GET /props?model=<id>` (config `hooks.on_startup`
      documented alternative, untested).
- [x] 3. `/running` for up-but-not-ready child — `state:"starting"`, flips to `"ready"`;
      a never-healthy child stays `"starting"` (verified on scratch instance ≥100 s).
- [x] 4. `/api/performance` VRAM — device-wide nvidia-smi (sees all processes, incl.
      non-swap), but the monitor pauses while idle.
- [x] 5. Failure surface — 500 to the triggering request, WARN in `/logs`,
      `error_msg` in activity; `/running` + `/v1/models` show nothing (scratch instance).

## Close-out

- [x] Every inventoried endpoint called, transcript captured, verdict written
      (transcripts and verdicts: `research/llama-swap-api.md`)
- [x] `research/llama-swap-api.md` written: per-area transcripts, panel verdicts, the five
      unknowns answered, exclusions/rejections, deviations (phase-0 gate not closed;
      dead `server.listen` key; persistent embedding not spared by unload-all)
- [x] `research/README.md` verified/unverified tables updated
- [x] Scratch instances and scratch configs cleaned up; main swap stopped; ports free
- [x] No new tests added (research task; transcripts live in the research file)
- [x] "What a panel cannot show" section written (per-model VRAM, failed-state from state
      endpoints, idle GPU staleness, TTL countdown, lifecycle history)
