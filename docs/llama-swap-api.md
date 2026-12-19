# llama-swap API — the control surface (live-verified reference)

**Target:** llama-swap **v279** (`8c8589e`, built 2026-12-04), the installed binary, run with the
production config (`/mnt/AI/AI_Runtimes/llama-swap/config.yaml`, `:8080`, 10 models: 6 LLM on
llama.cpp b13019, 4 audio.cpp; routing: `capacity` router since 2026-12-14 (before: persistent
`embedding` + non-exclusive `Audio` + exclusive LLM/TTS groups) — the fifth LLM, `qwen-35B-A3B`, was added to the config after the 2026-12-06 survey;
count re-verified against the config 2026-12-14). **Everything below was executed against a live instance on 2026-12-06** unless marked
*documented*. Route inventory cross-checked against v279's own source (read live through
`/api/mcp` → `code__read`, `internal/server/server.go`).

Survey instance: started manually, stopped after — swap has no persistent
start (`docs/inference-plane.md` → Startup). Failure-path probes ran on a
scratch instance (`127.0.0.1:8181`, explicit
`startPort: 5900`, two fake models), deleted after.

---

## Critical findings and deviations

1. **`server.listen` in the production config is dead config.** v279 has **no `server.listen`
   key** (verified: top-level schema via `/api/mcp` → `docs__get_config_schema` lists no
   `server`; a scratch config with `server.listen: 127.0.0.1:8181` bound the default `:8080`).
   Listen is a **`-listen` flag only**. Today it is harmless (config says `0.0.0.0:8080`,
   default is `:8080`), but any future port change via config would silently not happen.
   Not fixed during the survey (config owner's call).
2. **Unload-all does NOT spare persistent-group members.
   loaded, `POST /api/models/unload` killed it like any other model (verified live). Affects the
   generation-script OOM guard (design: `docs/open/inference/oom-guard.md`): it will also drop
   `embedding` before a render; it reloads on the
   next embeddings request (~1 s, CPU-only since 2026-12-14 — `--device
   none`, zero VRAM; the old `-ngl 0` still cost a ~314 MiB CUDA context,
   measured). Acceptable, but it was an open question —
   now settled: **spared by nothing; reload is cheap**.
3. **Two unload response shapes:** `POST /api/models/unload` → `{"msg":"ok"}`;
   `POST /api/models/unload/{id}` → plain `OK`. Both 200 even when nothing is running.
4. **`/api/mcp` is llama-swap's self-documentation MCP server** (protocol 2026-07-28,
   header-based: `Mcp-Method`, `Mcp-Name`, `Mcp-Protocol-Version`; 10 tools: `code__*`,
   `config__get_config`, `docs__*`, `sys__now`). It exposes v279's docs, config schema and
   source to any MCP client. Used heavily for this survey. **Noise for perch's panel** — but
   gold for development and for any agent working against swap.

---

## The five critical unknowns — answered

### 1. Non-chat paths: routed. Yes.

`POST /v1/audio/speech` with `{"model":"pocket_tts",...}` → **200, `audio/wav`**, 99,884 bytes,
valid RIFF/PCM 24 kHz (transcript in §Audio). `GET /v1/audio/voices?model=qwen3_tts` →
`{"model":"qwen3_tts","voices":["bella","clara"]}` **without starting the model** (`/running`
stayed empty). `/v1/audio/transcriptions` routing: verified live during the audio setup
(not re-run
here; nothing changed). Full model-dispatched route list (v279 source, `server.go:139-191`):
JSON-body POSTs include `/v1/chat/completions`, `/v1/responses`, `/v1/completions`,
`/v1/messages(+count_tokens)`, `/v1/embeddings`, rerank×4, `/infill`, `/completion`,
`/v1/audio/speech`, `/v1/audio/voices`, `/v1/images/generations`, `/sdapi/v1/txt2img|img2img`,
`/v1/systemone`, `/audioapi/v1/tasks/run` (+ versionless `/v/…` mirrors); form POSTs:
`/v1/audio/transcriptions`, `/v1/images/edits`; GETs: `/v1/audio/voices`, `/sdapi/v1/loras`,
`/props`, `/v1/realtime` (WS).

### 2. Load a model without an inference request: YES — `GET /props?model=<id>`

`/props` is a model-dispatched GET: swap starts the model, then forwards. Verified: `GET
/props?model=pocket_tts` → the child started (`/running`: `pocket_tts` ready) and the response
was audiocpp's `404 {"error":{"message":"unknown endpoint: /props"}}` — i.e. **the load happens
even when the child has no /props**. `GET /props?model=pocket_tts&autoload=false` → **no start**
and an explicit `409 {"src":"llama-swap","error":{"message":"model pocket_tts is not loaded;
autoload=false requests cannot start it"}}`. This is a **preload button** for the panel, 1:1
with a public endpoint. (Config-side alternative, documented not tested: `hooks.on_startup`.)

### 3. `/running` for an up-but-not-ready child: `state: "starting"`

During `qwen-27B-Q2` load (mmap, ~8 s): `/running` shows the record immediately with
`"state":"starting"`, flipping to `"ready"`. A child that never becomes healthy stays
`"starting"` (scratch `slow-model`, still `"starting"` after 100 s; client requests hang until
`healthCheckTimeout`, documented default 120 s — not waited out). **Distinguishable: yes** —
`starting` vs `ready` in both `/running` and SSE `modelStatus`. After a failed start the
record disappears (see unknown 5).

### 4. `/api/performance` sees VRAM inside child processes: YES — device-wide, not per-model

With `qwen-27B-Q2` loaded: series `pci:0000:08:00.0.gpu.mem.used` = **14,675,869,696 B**, matching
`nvidia-smi` (13,989 MiB used, whole card). The monitor is `nvidia-smi`: **it reports the entire
device**, so any process's VRAM (a swap child, ComfyUI, anything) is included. Caveat: **the
nvidia-smi monitor pauses while no model is loaded** — idle payload has no GPU device series and
`waitingForModel:["nvidia-smi"]`; it resumes when a model starts (documented:
`performance.disableIdlePause` opts out; snapshots every 5 s, **last hour kept in memory**).
Panel consequence: GPU-used is real and whole-device, but when swap is idle the stream stops —
the panel must treat idle GPU readings as stale/absent.

### 5. Failure surface: the triggering request 500s, logs record why, state endpoints say nothing

Scratch instance, model with `cmd` that exits 7:
- Triggering request: **500** `{"src":"llama-swap","error":{"message":"unspecific error:
  upstream command exited prematurely","type":"server_error","code":"internal_error"}}` (0.26 s).
- `GET /logs` (and the streams): `[WARN] group: starting broken-model failed: upstream command
  exited prematurely` — the **why**, with model id.
- `GET /api/metrics/activity`: row `{"model":"broken-model","resp_status_code":500,
  "error_msg":"unspecific error: upstream command exited prematurely", …}`.
- `GET /running` → empty; `GET /v1/models` → `"unloaded"`. **No failed-state flag anywhere in
  the state endpoints** — a failed model is indistinguishable from a never-started one unless
  you read logs/activity.

---

## Control semantics (live transcripts)

### Unload

```
POST /api/models/unload                      -> 200 {"msg":"ok"}     (idle: still 200)
POST /api/models/unload/pocket_tts           -> 200 OK               (46 ms, non-blocking)
                                              /running: [] ; audiocpp process gone
POST /api/models/unload with embedding loaded -> 200 {"msg":"ok"}; embedding KILLED (persistent
                                              group member NOT spared; reloads on next request)
```

### Pause / resume — "stop the world", not "suspend"

```
POST /api/models/pause   -> 200 {"paused":true}    (0.4 s)
  effects, all verified: every model process killed (/running: [], 0 children);
  in-flight SSE stream receives a final frame
    data: {"error":{"code":503,"message":"server is shutting down","type":"unavailable_error"}}
  and closes; new requests rejected:
    503 {"src":"llama-swap","error":{"message":"all inference is paused",
         "type":"server_error","code":"service_unavailable"}}
POST /api/models/resume  -> 200 {"paused":false}   (models reload lazily on next request)
```
Documented, not tested: pause survives config reload, cleared by restart; `startup preloading
is skipped` while paused. The rejected request still appears in `/api/metrics/activity`
(status 503) — swap records its own refusals.

### Cancel an in-flight request

In-flight ids arrive as SSE `inflight` events (`operation: snapshot|upsert`, full request
metadata: id, timestamp, model, req_path, method, headers, remote_ip).
```
POST /api/inflight/7/cancel -> 200 {"msg":"ok"}
  effect: the live stream simply closes — no error frame, no finish_reason. To the client it
  looks like a network truncation, not a clean cancellation. Model stays loaded.
POST /api/inflight/6/cancel (id no longer active) -> 404 {"src":"llama-swap",
  "error":{"message":"inflight request not found",...,"code":"not_found"}}
```

---

## State payloads (live transcripts)

### `GET /running` — 200; `{"running":[]}` when idle

Loaded record (qwen, trimmed to shape):
```json
{"running":[{"model":"qwen-27B-Q2","state":"ready",
  "cmd":"<full cmd with ${PORT} resolved to the child port>",
  "proxy":"http://localhost:5804","ttl":1800,"name":"qwen-27B-Q2","description":""}]}
```
`state` values seen: `starting`, `ready`. **Panel verdict: core** — one call = every row.

### `GET /v1/models` — 200; OpenAI list **plus loaded state and config metadata**

```json
{"data":[{"id":"qwen-27B-Q2","object":"model","created":1796572467,
  "owned_by":"llama-swap","name":"qwen-27B-Q2",
  "meta":{"llamaswap":{"family":"qwen3.8","machine_tuned":true,"mtp":true,
    "quant":"UD-Q2_K_XL","tier":"exclusive","type":"model","vision":false}},
  "status":{"value":"unloaded"}}], "object":"list"}
```
Audio models additionally carry `architecture` (modalities) and `capabilities`
(`audio_speech` / `audio_transcriptions`). Statuses seen: `unloaded`, `loaded`.
**Panel verdict: core** — the inventory + loaded/unloaded + rich per-model metadata.

### `GET /api/events` — SSE, the live-update channel

Envelope: `event: message` + `data: {"type":"<t>","data":"<JSON string>"}` (**double parse**).
Types (v279 source `apigroup.go:498-506`): `modelStatus`, `logData`, `activity`, `inflight`,
`uiConfig`, `profileChanged`, `pauseChanged`.
`modelStatus` data: full model list with `state`, `readySince`, `uptimeMs`, capabilities,
modalities — **richer than /running** (adds readySince/uptime).
On connect, current state is replayed immediately. **Panel verdict: core** — one persistent
connection replaces polling for rows + in-flight + pause state. (Polling `/running` +
`/v1/models` remains the viable fallback; cost comparison is §C's question.)

**Addendum (re-probed 2026-12-07, scratch v279 instance, fake models):** the on-connect
replay is a full snapshot, immediate, in this order: `modelStatus` (every configured model,
including `state:"stopped"` for unloaded — a state `/running` never shows), `uiConfig`,
`profileChanged`, `pauseChanged` (the current paused state), `inflight` snapshot. While
paused, `/running` → `[]` and `/v1/models` → all `unloaded` — **identical to idle**; the SSE
replay is the only surface that distinguishes paused from idle (no REST pause-state endpoint
exists; `GET /api/uiConfig` → 404). Also re-confirmed: a top-level config `listen:` key is
dead exactly like `server.listen` — listen is a `-listen` flag only.

### `GET /api/performance` — 200; time series

```json
{"enabled":true,"now":1796572467271,
 "devices":[{"id":"system","kind":"system",...},{"id":"cpu:0","kind":"cpu",...}, ...16 cores,
            {"id":"net:enp7s0","kind":"net",...},{"id":"pci:0000:08:00.0","kind":"gpu"?}],
 "series":[{"device":"system","metric":"load.1m","unit":"","source":"sysmon","t":[ms...],"v":[...]}],
 "waitingForModel":["nvidia-smi"]}
```
GPU series (present only while ≥1 model loaded): `gpu.mem.used|total` (bytes),
`gpu.util` (%), `gpu.temp` (C), `gpu.power` (W), `gpu.power.limit` (W), `gpu.fan` (%).
`?after=<ms>` = cursor: returns points with `t >= after` (verified: `?after=<now-10min>` →
120 pts, first t > cursor). Cadence 5 s; retention: **last hour in memory** (documented;
observed 229+ points with no cap hit). `performance.disabled: true` → 503 `{"enabled":false}`
(documented, not hit — our instance has it enabled).
**Panel verdict: relevant** — GPU memory/util/temp is the "is the card busy/room left" read.
Per-model VRAM is NOT here (device-wide only).

### `GET /metrics` — 200; Prometheus text

`llamaswap_cpu_util_percent{core}`, `llamaswap_memory_*`, `llamaswap_swap_*`,
`llamaswap_load_average{interval}`, `llamaswap_network_bytes_total{interface,direction}`; with a
model loaded also `llamaswap_gpu_temperature_celsius|gpu_util_percent|gpu_memory_used_bytes|
gpu_memory_total_bytes{gpu="pci:0000:08:00.0",id,name}`.
**Panel verdict: noise** — same data as `/api/performance`; scraping adds nothing perch needs.

### `GET /api/metrics/activity` — 200; paginated request log (`?page&limit`, default 25)

Row (full, real):
```json
{"id":3,"timestamp":"2026-12-06T17:08:27+01:00","src":"ip:127.0.0.1","model":"qwen-27B-Q2",
 "task":"chat","route":"local","req_path":"/v1/chat/completions",
 "resp_content_type":"text/event-stream","resp_status_code":200,
 "tokens":{"cache_tokens":0,"draft_tokens":0,"draft_rounds":0,"input_tokens":0,
 "output_tokens":0,"reasoning_tokens":-1,"prompt_per_second":0,"tokens_per_second":0},
 "duration_ms":7061,"capture_id":"26120616-7afb","has_capture":true,
 "metadata":{"fifo_priority":"0"},"error_msg":null}
```
`GET /api/captures/{capture_id}` → full request+response (headers + base64 bodies) — even the
503-paused refusal has a capture. `GET /api/metrics/stats` → request/token totals.
**Panel verdict: relevant** (recent-activity + "why did it fail" via `error_msg`); captures are
a debugging deep-dive, borderline noise for a panel.

### `GET /api/hardware` — 200; static snapshot captured at swap startup

`accelerators[0]`: `{vendor:"NVIDIA", model:"NVIDIA GeForce RTX 4070 Ti SUPER",
memory.capacity_bytes:17171480576, driver.version:"580.119.02", power_limit_watts:285}` plus
CPU/RAM/OS. **Panel verdict: relevant once** (card identity + total VRAM for the header).

### `GET /api/version` → `{"version":"v279","commit":"8c8589e","build_date":"2026-12-04T06:59:26Z"}`
**Panel verdict: footer material.**

### `GET /health` → `OK` (also `GET /wol-health`). **Panel verdict: liveness check.**

### Logs

- `GET /logs` → plain text tail of swap's proxy log (startup lines, pause/resume, per-model
  lifecycle WARNs).
- `GET /logs/stream` → stream **with history**; `?no-history` skips the backlog;
  `/logs/stream/{logMonitorID...}` per-monitor (e.g. one model's upstream stdout).
- `GET /api/events/logs?stream=proxy|upstream|http` → SSE `logData` events (400 without a
  stream param: `"at least one stream is required"`).
**Panel verdict: relevant** — this is the only "why did a model fail" surface (unknown 5);
a panel log view or failure hint reads from here.

### `GET /api/profiles` → `{"active":null,"profiles":[]}` (this config defines none)

`PUT /api/profiles/active` (runtime model-rewrite selection) — documented, not exercised (no
profiles exist here). **Panel verdict: noise on this box.**

### `GET /api/peers` → `[]`, `GET /api/tailcat` → `{"address":"","enabled":false,"models":[]}`

Clustering / remote-log-tail features, unused. **Panel verdict: noise.** `POST /api/peers/{peer}/refresh` same.

### `GET /ui` → 308 → `/ui/` (relative redirect, reverse-proxy-safe)

A Svelte PWA ("llama-swap"): pages for models dashboard, model detail, activity table,
performance graphs, hardware, logs, playground (chat + realtime), settings, help. It consumes
exactly the endpoints above. **Panel verdict: not perch's job to replicate** — it is the
browser surface. perch's value is the desktop at-a-glance panel; an "open swap UI" link (same
pattern as ComfyUI's) is the honest division.

### Error states (all verified)

Every swap-side error carries `{"src":"llama-swap","error":{message,type,param,code}}` —
**distinguishable from upstream/model errors** (which pass through untouched, e.g. audiocpp's
own 404 has no `src`).

| Situation | Status | Body |
|---|---|---|
| unknown model id | 404 | `"no router for requested model"` (`code:not_found`) |
| paused, any inference | 503 | `"all inference is paused"` (`service_unavailable`) |
| `autoload=false`, not loaded | 409 | `"…autoload=false requests cannot start it"` |
| child cmd dies | 500 | `"unspecific error: upstream command exited prematurely"` |
| unknown path | 404 | Go default `404 page not found` |
| cancel dead inflight id | 404 | `"inflight request not found"` |

---

## What a panel cannot show (the gaps that shape the UI)

- **Per-model VRAM.** No endpoint attributes VRAM per model/process. `/api/performance` is
  device-wide; `/running` has no memory field. A row can say "loaded / starting", the header
  can say "card: X of 16 GiB used" — but not "qwen holds 14 GiB". Building that in perch =
  per-child process accounting = **rejected** (logic leakage; and llama-server `/props` is
  engine-specific, not uniform).
- **A failed load, from state endpoints alone.** `/running` empty and `/v1/models`
  "unloaded" look identical for "never asked" and "asked and died". The why lives in
  `/logs` (WARN) and the activity row (`error_msg`). The panel needs the log tail or must
  show "last request to X failed" from activity.
- **Fresh GPU numbers while idle.** The nvidia-smi monitor pauses when no model is loaded;
  an idle panel has no live GPU stream (stale last samples only). If that matters for
  "room before something heavy", it's a swap config decision (`performance.disableIdlePause`),
  not perch logic.
- **TTL countdown.** `/running` gives `ttl` (config value, e.g. 1800) but no time-remaining
  or last-used timestamp. Eviction ETA cannot be shown without perch computing it = rejected.
- **Which checkpoint ComfyUI holds, audio model internals** — outside swap entirely
  (§B territory); swap can never answer these.
- **Load/unload history.** `modelStatus` SSE events are live-only; activity rows record
  requests, not lifecycle transitions. "It loaded at 17:08" is reconstructible only while
  the panel (or its SSE connection) was there to see it.

## Exclusions and rejections

- **`/comfyui/`, `/audiocpp/` passthroughs** — excluded by decision (ComfyUI stays out of
  swap, `docs/inference-plane.md`; comfy-cli
  cannot target path-prefixed bases; perch talks to ComfyUI directly). audio.cpp's own UI
  passthrough is likewise not perch's surface.
- **`/upstream/{path}` passthrough** — rejected for perch: routing raw upstream requests is
  inference-plane plumbing, and panel actions must map to swap's own API, not proxy bodies.
- **`/api/mcp`** — rejected for perch: it serves swap's docs/source to agents, not model state.
- **`/metrics` scraping** — rejected: redundant with `/api/performance`.
- **Building anything swap already owns** (eviction, TTL, routing, concurrency limits,
  globalConcurrencyLimit behavior) — untouched, per design intent.
- **No tests added.** This task is a survey; transcripts live here. Raw captures were
  ephemeral (`/tmp`), the shapes above are the durable record.

## Notes for the UI spec

- Two viable refresh primitives: **SSE `/api/events`** (push: rows, in-flight, pause, logs)
  vs **poll `/running` + `/v1/models`** (two tiny JSON calls). Both are cheap; the choice is
  a §C decision, not blocked on swap.
- A **preload button** maps 1:1 to `GET /props?model=<id>` (audiocpp children 404 on the
  forwarded GET — harmless, the model still starts; the panel should ignore that body).
- **Pause is destructive** (unloads everything, kills in-flight streams): label it as
  "stop all inference", not "suspend".
- Swap-side errors are machine-recognizable (`src:"llama-swap"`) — the panel can attribute
  failures to swap vs the model engine without guessing.
- The `ttl` in `/running` is the configured value; `uptimeMs`/`readySince` come via SSE
  `modelStatus` — enough for "loaded 12 min ago" without perch tracking time itself.
