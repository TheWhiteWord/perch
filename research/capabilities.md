# perch — capability inventory for the UI

**What this is:** everything perch can honestly show and do, distilled from the live API
surveys for designing the panel. Every row was executed against the real services on this
machine — llama-swap **v279** at `127.0.0.1:8080` and ComfyUI **0.34.2** at `127.0.0.1:8188`
(surveys 2026-12-06/07; pause-state probe re-run 2026-12-07) — not read off documentation.
Anything not verified is listed in *Pending* at the bottom: design around it, never on it.

**Full transcripts** (exact requests, responses, timings): `ls` = `docs/llama-swap-api.md`,
`cf` = `docs/comfyui-api.md`, `st` = `docs/stack-and-deps.md`. The environment reference is
`docs/inference-plane.md`; unresolved items live in `docs/open/`.

**What perch is:** a desktop panel answering one question — *what is running on this machine
right now, what is it using, and can I change that from here?* It observes and presses
buttons. It owns no state and no lifecycle logic, and it is never the only way to do
anything: every action below is a plain HTTP call any client could make. Closing perch
changes nothing about what is running.

## The two surfaces

- **llama-swap** (`:8080`) — owns every LLM and audio model: loading, unloading, routing,
  eviction. 7 models configured (4 LLM on llama.cpp, 3 audio.cpp); groups: a persistent
  `embedding` model, a non-exclusive audio group, an exclusive LLM/TTS group.
- **ComfyUI** (`:8188`) — the image-generation server, standalone (not behind swap).

The two are fully independent: one being down never blanks the other's section.

## llama-swap capabilities

| Capability | API | What the panel gets | Verdict | Transcript |
|---|---|---|---|---|
| Loaded-model rows | `GET /running` | Every loaded model: `{model, state, cmd, proxy, ttl, name, description}`; `state` is `starting` while loading, `ready` when up; `{"running":[]}` when idle | Core | `ls` §State payloads |
| Model inventory + state | `GET /v1/models` | All 7 configured models with `status.value` (`loaded`/`unloaded`) and metadata (`family`, `quant`, `tier`, `vision`; audio models also `architecture`, `capabilities`). Audio models are ordinary rows — nothing deeper is knowable about them | Core | `ls` §State payloads |
| Live updates | `GET /api/events` (SSE) | On connect replays a full snapshot: `modelStatus` (all models incl. `stopped`, with `readySince`/`uptimeMs`), `pauseChanged` (current pause state), `inflight` snapshot; then pushes live events (`modelStatus`, `inflight`, `logData`, `activity`, `pauseChanged`). Envelope: `data` holds a JSON string inside JSON (double parse). Polling `/running` + `/v1/models` is the viable fallback — but cannot show pause (row 7) | Core | `ls` §State payloads |
| Preload a model | `GET /props?model=<id>` | Starts the model without an inference request. The forwarded response may be the child's own 404 — ignore the body; the load still happens. `&autoload=false` → explicit 409, no start | Core (button) | `ls` §Critical unknowns |
| Unload one model | `POST /api/models/unload/{id}` | 200 `OK`, ~50 ms, non-blocking; 200 even when already idle | Core (button) | `ls` §Control semantics |
| Unload everything | `POST /api/models/unload` | 200 `{"msg":"ok"}`. Does NOT spare the persistent `embedding` model — it is killed too and reloads on its next request (~1 s). Label the button accordingly | Core (button) | `ls` §Control semantics |
| Stop all inference (pause) | `POST /api/models/pause` | 200 `{"paused":true}`. Destructive: unloads every model, kills in-flight streams (they get a final 503 frame), rejects new requests with 503 `"all inference is paused"`. This is *stop the world*, not *suspend* — the label must say so. While paused, REST looks identical to idle; only the SSE `pauseChanged` replay reveals the state | Core (button) | `ls` §Control semantics |
| Resume | `POST /api/models/resume` | 200 `{"paused":false}`; models reload lazily on next use | Core (button) | `ls` §Control semantics |
| Cancel an in-flight request | `POST /api/inflight/{id}/cancel` | 200 `{"msg":"ok"}`; ids come from `inflight` SSE events. The stream simply closes — no error frame, the caller sees a truncation. 404 on stale ids | Optional | `ls` §Control semantics |
| Card / CPU time series | `GET /api/performance` | Per-device series, 5 s cadence, last hour in memory, `?after=<ms>` cursor. GPU series (`mem.used/total`, `util`, `temp`, `power`, `fan`) is **device-wide** (nvidia-smi — includes ComfyUI's VRAM) and **pauses while no model is loaded**: idle readings are stale | Core ("does the card have room") | `ls` §State payloads |
| Card identity | `GET /api/hardware` | GPU name, VRAM capacity, driver — static per swap start; header material | Optional | `ls` §State payloads |
| Recent activity / last error | `GET /api/metrics/activity` | Paginated per-request rows: model, route, status code, `error_msg`, tokens, duration. A failed model start is visible here — not in any state endpoint | Optional (failure display) | `ls` §State payloads |
| Logs | `GET /logs`, `GET /logs/stream`, SSE `/api/events/logs?stream=proxy\|upstream\|http` | The only *"why did a model fail to start"* surface | Optional | `ls` §Logs |
| Liveness / version | `GET /health` → `OK`; `GET /api/version` → `{"version":"v279",…}` | Reachability check; footer | Optional | `ls` §State payloads |
| Link out | `GET /ui` | swap's own web UI (models, activity, graphs, playground). perch links to it, never replicates it | Optional (link) | `ls` §State payloads |

Attribution for free: every swap-side error is `{"src":"llama-swap","error":{message,
type, code}}`; errors from the model engines pass through untouched. The panel can always
say *who* failed (`ls` §Error states).

## ComfyUI capabilities

| Capability | API / mechanism | What the panel gets | Verdict | Transcript |
|---|---|---|---|---|
| Running state + card room | `GET /system_stats` (or port check `:8188`) | `comfyui_version`, device `vram_total` and `vram_free` — device-wide and **always fresh** (never pauses, unlike swap's monitor). The `vram_free` delta is the honest *"is something big held"*. Do not read `torch_vram_free`: misleading on this box (13.6 MB free even with SDXL resident — cudaMallocAsync pool). No `/health` route exists; liveness = port or this 200 | Core | `cf` §Display payloads |
| Start | spawn `~/.local/bin/comfyui` detached (setsid, log captured) | Ready in ~9–12 s; the port opening and the first 200 land within ~8 ms of each other. The server exposes no "starting" state — the blank window is the panel's own knowledge (it initiated the start). The captured log is the only *"why did it fail to start"* surface | Core (button) | `cf` §Lifecycle |
| Stop | `comfy stop --port 8188` (comfy-cli in the comfy-mcp venv) | Typed JSON envelope on stdout (`{ok, stopped, pid, untracked}`) + human line on stderr. Uniform: stops perch-, agent- and user-started sessions alike. Quiet port → `port_not_listening` (exit 1); a non-ComfyUI process on the port is refused (`unverified_process`) and left alive. Button feedback can be exact — no spinners | Core (button) | `cf` §Lifecycle |
| Restart | stop + start | Verified as a sequence; second start ready in 8.7 s | Core (button) | `cf` §Lifecycle |
| Queue state | `GET /queue` | `queue_running` + `queue_pending` — busy/idle and depth. The running entry carries its whole workflow, so the requested checkpoint is visible while it executes | Core | `cf` §Display payloads |
| Current / last job | `GET /api/jobs`, `GET /api/jobs/{id}` | Job status (`in_progress`/`completed`), timings, and the recorded workflow — the **only** place a checkpoint name ever appears. Must be labeled *"last job used X"*, never *"X is loaded"* | Core | `cf` §Display payloads |
| Queue nudge | `GET /ws` (observer) | `status` broadcasts (queue depth) for every submission. Polling is sufficient for state: 1 Hz on the three endpoints above costs ~2 ms/s of one core, ~1.6 KB/s | Optional | `cf` §Display payloads |
| Render progress | `GET /ws` (observer) `progress` / `progress_state` | Per-step and per-node progress, **broadcast to every socket iff the submission carried no `client_id`** (comfy-mcp/scripts; browser jobs stay private — live 2026-12-08). Step bar = running node's `value/max`; job bar = summed sampler steps (`max > 1` nodes — cached re-renders execute only the sampler, so node-count denominators lie); elapsed from `/api/jobs` `create_time`. Binary preview frames broadcast too and are skipped | Core (decided 2026-12-08, `docs/open/ui/comfy-job-progress.md` closed) | `cf` §Progress |
| Cancel current job | `POST /api/jobs/{id}/cancel` | Cancels the running job (interrupt → status `cancelled`, announced on /ws) or a pending one (dequeued — the job vanishes with no record). Idempotent; a lost race answers `{"cancelled": false}` | Core (button, live-verified 2026-12-08) | `cf` §Cancel + free |
| Pause | none | **Does not exist** (no route, no status — source-verified). A panel must not invent one client-side | Rejected | `cf` §Cancel + free |
| Render records (terminal outcomes) | `GET /api/jobs` terminal rows + `/ws` observed progress | Every render the server still remembers, newest first: `status`, run duration (`execution_start/end_time`), failed rows carry the full `execution_error`; the frozen bar/steps are what the observer saw (completed = 1.0 by definition, unobserved endings = 0.0); checkpoint and saved output per record from the detail fetch; the output's true dimensions are read from the image file itself via perch's preview cache — the jobs API carries none (added 2026-12-14). The WS `execution_error` event reaches no socket for client-less jobs — the poll is the failure surface. `pending` rows are never records. Records list = server truth + view-side dismissal (decided 2026-12-08) | Core (records list, More expander) | `cf` §Job outcomes |
| Free VRAM | `POST /free {"unload_models": true, "free_memory": true}` | Flags consumed at the worker's idle loop top; async release (latency unmeasured, `docs/open/inference/oom-guard.md`) | Core (button, in-contract decision) | `cf` §Critical findings |
| Link out | `http://127.0.0.1:8188` | ComfyUI's full UI is available whenever it runs (the frontend ships with the server; "headless" just means nobody has the tab open) | Optional (link) | `cf` §Display payloads |

ComfyUI errors are bare `404`s with no body — no JSON envelope (`cf` §Error shape).

## What the panel cannot show (the gaps define the UI)

- **Per-model VRAM, either service.** Both report device-wide totals only. A row can say
  "loaded / starting"; the header can say "X of 16 GiB used" — never "qwen holds 14 GiB".
  Per-model accounting was considered and rejected (shadow state; no endpoint exists).
- **Which checkpoint ComfyUI holds.** No endpoint names a resident model. The ceiling is
  *"last job used X"* from job records.
- **A failed load, from state endpoints alone.** `/running` empty + `/v1/models` all
  `unloaded` look identical for "never asked" and "asked and died". The why lives in
  activity rows and logs. **Never render "empty" as "all good."**
- **Fresh GPU numbers from swap while idle.** The nvidia-smi monitor pauses when no model
  is loaded; idle readings are stale. ComfyUI's `vram_free` is the always-fresh number.
- **TTL countdown / eviction ETA.** `/running` gives the configured `ttl`, no
  time-remaining. No countdown can be shown honestly (computing it in perch: rejected).
- **Load/unload history.** Lifecycle events are live-only. "It loaded at 17:08" is visible
  only while connected.
- **Pause vs idle.** Identical over REST; only the SSE `pauseChanged` replay tells them
  apart (re-verified 2026-12-07 on a scratch instance).
- **Progress on other clients' jobs.** An observer sees queue depth only.
- **Why ComfyUI stopped or died.** SIGTERM leaves no log trace; no crash surface exists.
  The captured start log is the only diagnostic perch will ever hold.
- **ComfyUI "starting" vs "down".** The server is silent until it is up (~9–12 s). The
  panel may claim "starting…" only for a start it initiated itself.

## Deliberately excluded (do not design around these)

- swap: `/metrics` (Prometheus; redundant with `/api/performance`), `/api/profiles` (none
  configured), `/api/peers` / `/api/tailcat` (clustering, unused), `/api/mcp` (agent
  tooling, not state), `/upstream/*` passthrough (inference plumbing, not panel actions).
- ComfyUI: `/models*`, `/object_info` (3.92 MB of node schema), `/history`, `/settings`,
  `/features`, `/embeddings` — disk inventory and UI config, not state. perch is not a
  model browser.
- Replicating either service's own web UI — link out instead.
- Anything requiring perch-side logic (eviction, TTLs, residency tracking, per-model VRAM
  accounting, retries): every panel action maps 1:1 to a public upstream endpoint.

## Platform constraints (all verified on this box)

- **Stack:** system Python 3.12 + GTK 4.14 + libadwaita 1.5 (PyGObject 3.48.2) — zero new
  packages. libadwaita is the native GNOME/COSMIC look. (`st` §Recommendation)
- **Tray, GNOME 46 / X11 (the verified surface):** icon renders in the top bar via SNI over
  DBus. **Double-click → `Activate` → opens the window. A single left-click is dead unless
  a D-Bus menu is attached** — either design for double-click activation, or ship a minimal
  D-Bus menu ("Open perch" → window). The tray item must expose a `Menu` property or GNOME
  silently drops it. Middle-click (`SecondaryActivate`) is available. (`st` §Top bar)
- **Failure behavior — the part panels get wrong** (`st` §Failure behaviour):

  | Situation | Panel state |
  |---|---|
  | swap down | explicit **unreachable** banner on the swap section; swap actions disabled; ComfyUI section unaffected |
  | ComfyUI down | normal **stopped** state, not an error; Start enabled |
  | swap up, model crashed | looks empty — show the last error (activity/logs), never "all good" |
  | slow / partial | per-section timeout, partial render, no freeze; `idle/empty` is never conflated with `unreachable/error` |

- **Stateless:** read on open, poll while open. A 1 s cycle of everything costs ~2 ms/s of
  one CPU core and a few KB/s. No caching, no shadow state: every frame is a fresh
  snapshot; "stale/disconnected" is an explicit rendered state, never silence.
- **Distribution:** `.desktop` launcher + session autostart (perch starts with the session;
  the servers are never started by perch — its boot path opens two sockets and renders
  whatever it finds, including "down").

## Pending — settled before implementation, not the UI's concern

- COSMIC session: tray render + which click activates (host source-verified; one script
  run pending). GNOME Wayland: same extension, one render check pending.
- `cosmic-session` honoring XDG autostart (one check).

Safe bound already baked into the constraints above: the design must at minimum work under
the verified GNOME X11 semantics — anything COSMIC adds can only refine, not break, it.
