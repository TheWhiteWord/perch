# ComfyUI — display + lifecycle (live-verified reference)

**Target:** ComfyUI **0.34.2** (Easy-Install portable, `/media/theww/AI/ComfyUI-Easy-Install/ComfyUI`),
served on `127.0.0.1:8188` by the user's launcher `~/.local/bin/comfyui` (embedded python,
`main.py --preview-method auto --fast-disk`). Stop tool: comfy-cli **1.16.0** from the comfy-mcp
venv (`/home/davide/.local/share/comfy-mcp/bin/comfy`, `VIRTUAL_ENV` set to that venv).
**Everything below was executed against a live instance on 2026-12-06** unless marked
*documented* or *source-verified*. Route inventory taken from the installed 0.34.2 source
(`server.py` — 27 routes; `app/` — settings/users/`/experiment/models*`), then each candidate
was called live.

Survey method matched the decided perch mechanism: instance started detached exactly as the
panel's start button will spawn it, stopped with `comfy stop --port 8188`. GPU was idle before
(553 MiB) and after (496 MiB) the survey.

---

## Critical findings and deviations

1. **Nothing reports the loaded checkpoint** (critical unknown 1 → **no**). With a real SDXL
   checkpoint resident in VRAM (~7.0 GiB delta, confirmed by `nvidia-smi`), no state endpoint
   names it or flags "a checkpoint is loaded": `/system_stats` is memory-only, `/queue` and
   `/api/jobs` are empty once the job finishes, `/models*` is disk inventory. The only place a
   checkpoint name appears is **inside job records** (`/api/jobs`, `/history`) — the workflow
   the job *requested*. Derivable, honestly labeled: "last job used X" + the `vram_free` delta.
   Building residency tracking in perch = **rejected** (shadow state, directive: zero owned truth).
2. **`torch_vram_free` is a red herring on this box.** With the cudaMallocAsync backend,
   torch's own pool is tiny (`torch_vram_total` 33.5 MB): idle `torch_vram_free` 25.0 MB, and
   **with SDXL loaded it is 13.6 MB** — it does not move meaningfully when a checkpoint loads.
   The honest "is something big held" number is the **`vram_free` device delta**
   (15.86 GiB idle → 8.86 GiB loaded; and unlike swap's nvidia-smi monitor it never pauses).
3. **`comfy stop --port 8188` is the uniform stop** (critical unknown 2 → **yes**). It killed
   this survey's manually-launched, CLI-untracked instance (`"untracked": true`, exit 0),
   released the GPU, and behaves cleanly when the port is quiet (`port_not_listening`,
   exit 1). Its identity-proof is real: a scratch non-ComfyUI server on `:8188` was **refused**
   with a precise error and left alive. Restart = stop + start, verified end-to-end.
4. **A stop leaves no trace in the captured log.** SIGTERM shutdown produces no log lines —
   the log ends at the last prompt execution. A panel cannot show "why is it down" from
   ComfyUI's own output; there is also no `/health` route (source-verified). Liveness =
   port check or `GET /system_stats` (both flip within ~8 ms of each other).
5. **WS progress is private; broadcasts are queue-only — for client'd
   submissions.** A passive `/ws` observer (perch's only possible role —
   perch never submits prompts) receives only `status` broadcasts
   (`queue_remaining`); `progress_state` and preview images are addressed to the *submitting*
   client's socket (`comfy_execution/progress.py` passes `server_instance.client_id`).
   Observed live: a full 1-step render produced 4 `status` events and zero progress events
   on the observer socket. **Amended live 2026-12-08:** `execution.py` sets
   `server.client_id = None` when the submission carried no `client_id` — and a
   `None` sid in `server.send_json` *broadcasts to every socket*. A
   `POST /prompt` without `client_id` (comfy-mcp, curl, scripts — the panel's
   actual job source) delivered `progress` and `progress_state` to the observer
   live (§ Progress). Browser-submitted jobs keep private progress; the panel
   degrades to elapsed + dots, never a faked bar.
6. **Scope deviations (recorded, deliberate):** the brief's OOM-guard pre/post and
   manual-`/free` rows were **not re-tested** in the 2026-12-06 survey — the brief marks
   `POST /free` and OOM coordination out of scope; the pre-guard questions were already
   answered live in the llama-swap survey (`docs/llama-swap-api.md`). The
   `/free` release latency is measured since 2026-12-07 (§ Cancel + free). The desktop
   window (`run_comfyui_desktop.sh --remote`) was verified earlier (view-only) and was not
   re-opened.

---

## Lifecycle — live transcripts

### Start (decided mechanism, executed as perch will)

```
setsid ~/.local/bin/comfyui > log 2>&1 < /dev/null &     # detached, output captured
spawn -> TCP port 8188 open : +12.14 s (cold) / +8.74 s (second start)
port open -> first 200 GET /system_stats : +8 ms         # same instant, effectively
process survives the spawning shell                       # verified (found by a later, unrelated shell)
log: 163 lines at startup, incl. ComfyUI-Manager remote-cache fetches
     (startup touches the network; last line: "To see the GUI go to: http://127.0.0.1:8188")
```

**Panel verdict:** start = spawn detached + poll `:8188` (port or `/system_stats`, equivalent);
expect ~9–12 s to ready. Log capture works and is the only "why did it fail to start" surface
(e.g. a bad model path would appear here, unverified — no failure start was forced).

### Stop — venv comfy-cli 1.16.0, `comfy stop --port 8188`

```
--dry-run (live, untracked instance):
  exit 0; envelope: {ok:true, stopped:false, dry_run:true, verified:true, untracked:true,
                    pid:6494, cmdline:[python, main.py, --preview-method, auto, --fast-disk],
                    cwd:"/mnt/AI/ComfyUI-Easy-Install/ComfyUI"}
  stderr text: "Would stop ComfyUI on port 8188 (pid=6494)"
  instance untouched (still 200)

real stop (same live, untracked instance):
  exit 0; envelope: {ok:true, stopped:true, pid:6494, port:8188, untracked:true}
  stderr text: "ComfyUI on port 8188 is stopped. (pid=6494)"
  port closed, process gone, GPU released (7.5 GiB used -> 0.46 GiB)

stop while port quiet:
  exit 1; {ok:false, error:{code:"port_not_listening",
            message:"Nothing is listening on port 8188.",
            hint:"check the port, or run `comfy stop` …"}}

plain `comfy stop` (no --port, nothing CLI-tracked):
  exit 1; {ok:false, error:{code:"no_background_server",
            message:"No ComfyUI is running in the background."}}   # only stops CLI-tracked

identity proof (scratch `python3 -m http.server 8188`):
  exit 1; {ok:false, error:{code:"unverified_process",
            message:"Refusing to stop pid 7896 on port 8188: it cannot be identified as
                     ComfyUI (the process holding the port is not a python `main.py` command line).",
            details:{pid, cmdline, cwd, reason, http:"not_probed"}}}
  scratch server left ALIVE
```

**Zombie-child caveat (live, 2026-12-07):** a ComfyUI spawned by a *living* parent that
never reaps (`subprocess.Popen` + `start_new_session`) stays a zombie after the SIGTERM,
and the CLI's pid-death check then reports `{code:"stop_failed", message:"Failed to stop
pid N on port 8188."}` **for a stop that worked** (port closed, GPU released). A parent
that spawns ComfyUI must reap the exit — perch's start executor runs a daemon
`Popen.wait()` thread for exactly this; the envelope is accurate again (re-verified).

**Panel verdict:** the CLI emits a machine-parseable envelope on stdout **and** a human line on
stderr — the panel can consume either. "Already stopped" and "not ComfyUI on the port" are
distinct, typed errors; the button never needs to guess. Restart = stop + start, verified as a
sequence (second start ready in 8.7 s).

### Cancel + free (control endpoints, live 2026-12-07; lifecycle extended live 2026-12-08)

```
POST /api/jobs/{id}/cancel   → 200 {"cancelled": true}
  mid-render on a 20-step 1024×1024 job: terminal status in /api/jobs
  becomes "cancelled" (a third status value — the display survey had
  seen in_progress/completed only); the requested checkpoint stays
  resident (cancel stops the job, it does not unload anything)
  the interrupt is announced on /ws as "execution_interrupted"
  {prompt_id, node_id, node_type, executed, timestamp} — sent to the
  submitting client, or broadcast to every socket for a client_id-less
  submission (the perch observer hears it; live-verified mid-sampler)

a PENDING job cancelled (live): {"cancelled": true} and the row is
  DEQUEUED — it vanishes from /api/jobs entirely, no history row, no
  "cancelled" record. A cancel that loses the race (job finished
  first) → {"cancelled": false}, the job stays "completed".

POST /api/jobs/cancel {"job_ids": [...]}   → batch; same mechanics per id
POST /interrupt {"prompt_id": ...}        → legacy untargeted/targeted interrupt
```

**No pause exists** (source-verified 0.34.2, confirmed against all
reachable upstream history): no route, no status, no mechanism — a
panel must not invent one client-side.

### Job outcomes — failure (live 2026-12-08)

Statuses in `/api/jobs` rows: `pending` (a queued job, newest-first in
the list), `in_progress`, `completed`, `cancelled`, `failed`
(`status_str "error"` without an interrupt; an interrupted job is
`cancelled` — `jobs.py` normalize).

```
failed row (list, live — a 2048² latent OOM):
{"id": "f99ba970-…", "status": "failed", "create_time": …,
 "execution_start_time": …, "execution_end_time": …,
 "execution_error": {"node_id": "3", "node_type": "KSampler",
   "exception_type": "torch.OutOfMemoryError",
   "exception_message": "Allocation on device 0 would exceed allowed
     memory. (out of memory) … multi-line, with CUDA tips",
   "traceback": [...], "current_inputs": [...], "timestamp": …},
 "outputs_count": 0, …}
```

- **The list row carries the full `execution_error`** — a 1 Hz poll
  sees a failure with zero extra requests, for every submission type
  including browser jobs. A `cancelled` row carries none (a cancel is
  not an error). Terminal rows also carry `execution_start_time`/
  `execution_end_time` (live-verified on completed, failed and
  cancelled rows) — the record's run duration; a cancelled-pending job
  is dequeued and never becomes a row at all.
- **The WS `execution_error` event reaches no socket for client_id-less
  jobs**: `execution.add_message` sends only when
  `server.client_id is not None or broadcast`, and the error message is
  `broadcast=False` — so for comfy-mcp/script submissions it is recorded
  but never sent (source-verified; the live observer confirmed zero
  `execution_error` events during the failing render). The poll is the
  only reliable failure surface.
- Submit-time validation failures (bad node ids, out-of-range widget
  values — every numeric input is range-checked) never become jobs:
  `POST /prompt` answers 400 with `node_errors`. A `failed` job is
  always a *runtime* failure (OOM, missing file at execution, …).

POST /free {"unload_models": true, "free_memory": true}   → 200, empty body
  with SDXL resident after a render: used 7.10 → 0.75 GiB within ~1 s —
  the async release is fast on this box; a panel may promise only
  "requested" and let its next readings show the drop

---

## Display payloads — live transcripts (ComfyUI 0.34.2, `:8188`)

### `GET /system_stats` — 200; the state row

```json
{"system": {"os":"linux", "ram_total":33521549312, "ram_free":24577732608,
  "comfyui_version":"0.34.2", "required_frontend_version":"1.49.6",
  "python_version":"3.12.3 …", "pytorch_version":"2.10.0+cu130",
  "embedded_python":false, "deploy_environment":"local-git",
  "argv":["main.py","--preview-method","auto","--fast-disk"]},
 "devices":[{"name":"cuda:0 NVIDIA GeForce RTX 4070 Ti SUPER : cudaMallocAsync",
  "type":"cuda", "index":0,
  "vram_total":16710500352, "vram_free":15861678080,          /* idle */
  "torch_vram_total":33554432, "torch_vram_free":25034752}]}
```

- Idle → after loading SDXL/JuggernautXL (6.6 GiB file, weights ~7.0 GiB staged):
  `vram_free` **15.86 → 8.86 GiB**; `torch_vram_free` 25.0 MB → 13.6 MB (see finding 2).
- `vram_free` is **device-wide** (includes every other process, like swap's nvidia-smi
  monitor) but is always fresh — ComfyUI computes it per request; no idle pause.
- `argv` echoes the launcher's flags; `deploy_environment: "local-git"` — enough to
  identity-proof an install in a header if ever needed.
- 1104 B, 1.4 ms median. **Panel verdict: core** (running-light + honest card-room read).

### `GET /queue` — 200; `{"queue_running":[], "queue_pending":[]}` when idle

Running entry (captured mid-job, trimmed): `[priority, prompt_id, <full prompt graph>,
{"client_id":…, "create_time":…}, [output_node_ids]]` — the running job carries its **entire
workflow**, so the requested `ckpt_name` is visible while it executes. 42 B idle, 0.3 ms.
**Panel verdict: core** — busy/idle + depth.

### `GET /api/jobs` (list) and `GET /api/jobs/{id}` — 200; the current/recent-job row

```json
{"jobs":[{"id":"cf89a1d7-…", "status":"in_progress", "priority":0, "create_time":1796660360624,
  "outputs_count":0, "previewable_outputs_count":0}],
 "pagination":{"offset":0,"limit":null,"total":1,"has_more":false}}
```
After completion, `/api/jobs/{id}` adds `execution_start_time`/`execution_end_time` (4.95 s
run), `outputs` (temp png), `execution_status.messages`
(`execution_start`/`execution_cached`/`execution_success`), and the **full workflow** under
`workflow.prompt` — the only durable home of "which checkpoint did the last render use".
Unknown id → `404 {"error":"Job not found"}`. Statuses seen: `in_progress`, `completed`.
**Panel verdict: relevant** — one small call gives current job + last job's checkpoint name.

### Inventory — `GET /models`, `/models/{folder}`, `/experiment/models`, `/experiment/models/{folder}`

- `/models` → 56 folder names (checkpoints, loras, vae, …, many custom-node folders).
- `/models/checkpoints` → `["SDXL/JuggernautXL.safetensors"]` (names only; 33 B).
- `/experiment/models/checkpoints` → adds `pathIndex`, `modified`, `created`,
  `size: 7105350536` (disk metadata; 141 B).
- Neither carries load state (verified with the checkpoint resident — no flag, no marker).
**Panel verdict: noise for a panel** (perch is not a model browser; disk size is not panel truth).

### `GET /object_info` — 200, **3.92 MB, 0.21 s** (node schema for the whole graph)
**Panel verdict: noise.**

### `GET /history`, `GET /history/{prompt_id}` — 200; `{}` when empty
Per-prompt: the full prompt graph + outputs + status — same checkpoint-name information as
the jobs API, older shape. **Panel verdict: noise** (redundant with `/api/jobs`).

### `GET /features` — 200; server capability flags
`{"supports_preview_metadata":true, "max_upload_size":104857600, …}` — API-frontend contract,
not state. **Panel verdict: noise.** Same for `/settings` (10.5 KB of UI palettes) and
`/embeddings` (`[]`).

### `GET /ws` — observer role verified live

Connect (with or without `clientId`) → immediate `status` broadcast:
`{"type":"status","data":{"status":{"exec_info":{"queue_remaining":0}},"sid":…}}`.
During a full render on another client's prompt: **only `status` broadcasts**
(queueRemaining 0→1→0). Progress/node events go to the submitting socket only.
**Panel verdict: optional nudge only; polling is sufficient** (see costs below)
— *for state*. For render progress the WS is the only source (§ below).

### Progress — `/ws` events (live 2026-12-08)

Perch's observer connects without `clientId` and receives the two progress
events **iff the job was submitted without a `client_id`** (finding 5
amendment; every capture below is a live event from the production
0.34.2 instance, `POST /prompt` without `client_id`,
observer socket):

```
{"type":"progress","data":{"value":2,"max":4,
  "prompt_id":"55a78704-…","node":"3"}}                    # per step of the running node

{"type":"progress_state","data":{"prompt_id":"55a78704-…","nodes":{
  "4":{"value":1.0,"max":1.0,"state":"finished",…},        # every started node,
  "5":{"value":1.0,"max":1.0,"state":"finished",…},        # loaders/decoders at max 1.0
  "3":{"value":2,"max":4,"state":"running",…}}}}           # samplers at their step count
```

- States seen: `running`, `finished`; a finished sampler reports `value == max`.
  A full 4-step render: 4 `progress` + 18 `progress_state` + 4 `status` events.
- **The node set grows as the graph executes** (each node appears when it
  starts), and **cached nodes never appear at all**: on a re-render with an
  unchanged prefix only the sampler executes, and the event carries nothing
  else. Verified live: a 10-step re-render over a 7-node cached workflow
  broadcast exactly one node — the sampler — for the whole run.
- Preview images broadcast as large binary frames when the submitter is
  client-less too; an observer that ignores binary frames pays nothing.

**Bar math (decided from the above, live-checked):** the job-level green bar
is `Σ value / Σ max` over *step-reporting nodes only* (`max > 1`) — combined
sampler progress, monotonic within a job (a second sampler extends the same
fraction), 1.0 when sampling is done, correct under caching. Node-count
denominators are rejected: the workflow's node count read 14% at 95% done on
a cached re-render (live), and the event's own growing node count runs the
bar backwards at every node start. The amber bar is the running node's
`value/max` straight from `progress`. Elapsed time is poll truth:
`/api/jobs`' `in_progress` row carries `create_time` (epoch ms) from submit
to completion.

### Error shape
Unknown path → `404`, empty body (no JSON error envelope — unlike llama-swap's typed errors).

---

## Critical unknown 1 — full transcript (can ComfyUI say which checkpoint it holds?)

Method: submitted a real 1-step, 64×64 SDXL prompt (`POST /prompt` → 200
`{"prompt_id":"cf89a1d7-…","number":0,"node_errors":{}}`); checkpoint genuinely loaded
(`vram_free` 15.86 → 8.86 GiB; `nvidia-smi` 7.5 GiB; log: "Model SDXL prepared for dynamic
VRAM loading. 4896MB Staged."). Then grepped every introspection endpoint for the
checkpoint name:

| Endpoint | Names the checkpoint? |
|---|---|
| `GET /system_stats` | no (memory only) |
| `GET /queue` (after job done) | no (empty) |
| `GET /api/jobs` list | no (status/timing only) |
| `GET /api/jobs/{id}` / `GET /history/{id}` | **yes — inside the recorded workflow** (requested, not residency) |
| `GET /models/checkpoints`, `/experiment/models/checkpoints` | disk listing only |
| `GET /features`, `/settings`, `/embeddings` | no |

**Answer: no.** Residency is invisible; the panel's honest promise is *memory held* +
*last job's checkpoint* (labeled "last used", since an older model can still be resident
alongside a newer job's).

## Critical unknown 2 — `comfy stop --port` coverage

Yes: killed the **manually-launched** (untracked) instance; by the CLI's own port-holder
lookup this covers perch-, agent- and user-started sessions alike (one mechanism, one
identity-proof). Quiet port → `port_not_listening` (exit 1). Refusal for non-ComfyUI holders
verified. Transcripts above.

## Critical unknown 3 — polling cost (20 sequential calls each)

| Endpoint | Payload (idle) | Median | Max |
|---|---|---|---|
| `GET /system_stats` | 1103 B | 1.4 ms | 1.8 ms |
| `GET /queue` | 42 B | 0.3 ms | 0.4 ms |
| `GET /api/jobs` | 465 B | 0.3 ms | 0.5 ms |

A panel polling all three **every second costs ~2 ms/s of one CPU core and ~1.6 KB/s**.
Polling is free; no subscription is needed on cost grounds.

---

## What a panel cannot show (ComfyUI side)

- **Loaded checkpoint identity / residency list** — no endpoint exposes it (unknown 1).
  "Last used" from job records is the ceiling, and it must be labeled as such.
- **VRAM per model** — `vram_free` is device-wide; ComfyUI reports no per-model accounting
  (same gap as llama-swap). Only the aggregate delta is honest.
- **Why it stopped or died** — SIGTERM leaves no log trace (verified); no `/health`, no
  crash surface. The panel can show running/not-running, not reasons. The captured start log
  is the only diagnostic perch will ever hold.
- **Progress for client'd jobs** — WS progress is addressed to the submitting
  client; an observer panel sees queue depth only (and can read `/api/jobs`
  for per-job state) *when the submitter identified itself*. Client-less
  submissions broadcast progress to every socket (§ Progress, live 2026-12-08).
- **"Starting" vs "ready"** — unlike swap's `state:"starting"`, ComfyUI presents no
  intermediate state: the port simply is not listening until the server is up (~9–12 s
  blank window). The panel should show "starting…" by its own spawn knowledge, which is
  legitimate (it started it), or just "not running" if it didn't.

## Exclusions and rejections

- **`POST /free`, allocation contracts, OOM coordination** — the OOM-guard brief
  stays out of scope; the release latency itself is now measured (§ Cancel + free).
  `docs/open/inference/oom-guard.md` keeps the coordination question.
- **Perch as MCP client / supervisor / keep-alive** — rejected in phase 0 (Task 4); nothing
  here changes it: the three buttons map to one spawn and one CLI command.
- **Residency tracking, "what's loaded" caching, per-model VRAM computation in perch** —
  rejected: shadow state (zero-owned-truth directive).
- **`/object_info`, `/history`, `/settings`, `/features`, `/embeddings`, `/models*`** —
  excluded from the panel: node schemas, UI config, disk inventory; not state.
- **`POST /api/jobs/{id}/cancel`** — live-verified (§ Cancel + free): `200
  {"cancelled": true}`, terminal status `cancelled`; in perch's contract by
  decision (`specs/ui-design.md` → Intents).
- **No tests added** — research task; transcripts here are the durable record, raw captures
  in `/tmp` were deleted after write-up.

## Notes for the UI spec

- **Row content:** running/not (port or `/system_stats` 200), card-room (`vram_free`),
  current job + last-used checkpoint (`/api/jobs`), queue depth (`/queue`), "open UI" link
  (`http://127.0.0.1:8188`, available whenever it runs — same server, `docs/inference-plane.md`).
- **Buttons:** start = detached spawn + ~10 s "starting…" window; stop/restart = one CLI call
  with a typed envelope (`ok`, `stopped`, `untracked`, or `port_not_listening` /
  `unverified_process` errors) — button feedback can be exact, not spinners.
- **Refresh primitive:** 1 s polling of three tiny endpoints; optional `/ws` `status` events
  as an interrupt source (connect without `clientId`; ignore everything but `status`).
- **Error display:** distinguish connection-refused (not running) from HTTP errors (running
  but broken) per the explicit-error-states directive; ComfyUI's bare 404s carry no JSON.
- **Do not read `torch_vram_free`** for anything panel-facing on this box; use the
  `vram_free` delta (finding 2).
