# Phase 1 — research brief: what can perch see and do?

**Purpose:** perch's design depends on what the two APIs expose. Answer that by **testing**,
not by reading. Anything not executed against a live service is marked unverified and may not
be used as a design assumption.

**Runs after** phase 0's gate: one swap instance owning every process.

**Deliverables:** `research/llama-swap-api.md`, `research/comfyui-api.md`,
`research/stack-and-deps.md`, and `research/capabilities.md` (the inventory the UI specialist
receives).

## Method

For every endpoint: call it, record the request, the exact response shape, the status codes,
and what happens when the thing it reports is absent. A doc quote is not evidence; the
transcript is.

---

## A. llama-swap — the control surface

This is where perch's actions come from. Enumerate exhaustively from v279's own `/ui` and
docs, then **call each one** against the live instance. For each: useful for a panel, or
noise.

Candidates to verify (not a complete list):

| Area | Candidate | Question for the panel |
|---|---|---|
| State | `GET /running` | What is in a record? Enough to render a row? |
| State | `GET /v1/models` | Does it include loaded state? |
| State | `GET /api/profiles` | Do profiles matter to a human? |
| Metrics | `GET /api/performance` | Per device/metric granularity, retention, `?after=` |
| Metrics | `GET /metrics` | Prometheus — richer? Worth scraping? |
| Control | `POST /api/models/unload[/:id]` | Does it block? What if not running? |
| Control | `POST /api/models/pause` / `resume` | What does pause mean for in-flight requests? |
| Control | `GET /ui` | Is swap's own UI better than anything perch would build? |
| Logs | any endpoint? | If not, how does a panel show why a model failed to start? |

**Critical unknowns:**

1. Does swap route non-chat paths (`/v1/audio/speech`, `/v1/audio/transcriptions`) to models,
   or only OpenAI chat/embeddings? Determines whether audio can live under swap at all.
2. Can swap load a model without a request to it?
3. What does `/running` show for a `cmd`-spawned process that is up but has no model loaded?
   Is that distinguishable from loaded?
4. Does `/api/performance` see VRAM consumed *inside* a child process, or only its own loads?
5. Failure surface: when a model's `cmd` fails, is there any endpoint that says so?

## B. ComfyUI — display + lifecycle buttons

ComfyUI stays out of swap with no supervisor: lifecycle belongs to whoever needs it —
the agent session (comfy-mcp's launch/stop/restart trio), the user (launcher +
full-page UI), or perch (decision 2026-12-06: the panel gets start / stop / restart).
The swap⇄ComfyUI OOM question is decided: a guard in the generation scripts
(unload swap models before, `/free` after — see phase-0 notes, Task 4).

**One server, no modes (live-verified 2026-12-06):** there is no "headless" vs
"web UI" ComfyUI — `main.py` always serves the frontend on the same `:8188` as the
API (`system_stats` reports `required_frontend_version`; no headless flag exists).
"Headless" means nobody has the tab open. `run_comfyui_desktop.sh` is the same server
plus a pywebview window (same port, own pid file — not a second instance). So perch's
start/stop/restart and the agent's trio drive the same process, and the user's
full-page UI is available at `127.0.0.1:8188` whenever it runs — the row can offer
an "open UI" link. One shared lifecycle: an agent stop closes the user's tab too.

**Mechanism (decided, amended same day):** start spawns the existing `comfyui`
launcher (`~/.local/bin/comfyui`, on PATH — the user's own command) detached, output
captured to a log. Stop is the venv comfy-cli's `comfy stop --port 8188`
(`/home/davide/.local/share/comfy-mcp/bin/comfy`, `VIRTUAL_ENV` set to the embedded
python) — comfy-cli's stop-port path identity-proofs and stops whatever holds :8188,
so one stop covers perch-started, agent-trio-started, and manual `comfyui` sessions
alike. Restart = stop + start; state = `:8188/system_stats` / port check. Not an MCP
client (its value is agent-shaped; a panel is a program), not systemd (nothing to
keep alive — buttons only, no supervision).

| Area | Source | Question |
|---|---|---|
| Lifecycle start | spawn `~/.local/bin/comfyui` detached | Detach correctness (survives perch closing), log capture, startup time |
| UI-on-start | poll `:8188` → `run_comfyui_desktop.sh --remote 127.0.0.1:8188` | Reliable "ready" signal (port vs `/system_stats` 200); window is a view only — close ≠ server stop (remote mode verified: pywebview window, no server lifecycle) |
| Lifecycle stop | venv `comfy stop --port 8188` | Stops both comfy-cli-tracked AND manual-launcher sessions? Exit codes when the port is quiet? |
| OOM guard, pre | script (`_common.py`) → swap `GET /running` + per-id unload, poll ≤30 s, fail-open | Does unload block? In-flight requests? Persistent group (embedding) refused or spared? Exit when idle? |
| OOM guard, post | script `finally` → `POST /free {"unload_models": true, "free_memory": true}` | Async release timing (flags consumed at loop top — verify the drop lands) |
| Manual free | perch button → `POST /free` | Same async semantics; what feedback does the button give? |
| State | `GET /system_stats` (direct `:8188`) | Enough for a running/not light on the lifecycle row? |
| Stats | `GET /system_stats` | `vram_free` vs `torch_vram_free` — which honestly says "a checkpoint is loaded"? |
| Queue | `GET /queue` | `queue_running`, `queue_pending` shape |
| Jobs | `GET /api/jobs`, `/api/jobs/{id}` | Is there a current-job row worth showing? |
| Inventory | `GET /models`, `/object_info` | Would a panel ever show these, or is it noise? |
| Events | `GET /ws` | Progress events — worth a subscription, or is polling enough? |

**Critical unknowns:**

1. Can ComfyUI report **which checkpoint** it currently holds? If not, the panel can only
   show memory, not names — that changes what the UI can promise.
2. Does `comfy stop --port 8188` stop both a comfy-cli-launched and a manually-launched
   ComfyUI, and what does it report when the port is quiet? (Plain `comfy stop` only
   kills the CLI's own recorded pid and refuses otherwise — the panel needs the uniform
   path; the installed CLI ships `--port`.)
3. Cost of polling `/system_stats` and `/queue` while a panel is open.

Explicitly **out of scope**: keeping ComfyUI alive (buttons only — perch supervises
nothing), `POST /free`, allocation contracts, and the swap⇄ComfyUI OOM coordination —
that is its own upcoming discussion.

## C. Stack and integration

Answer with a recommendation and its cost, not a survey:

- **Top bar on GNOME 46 / X11** — what is actually available? (Extension needed? Which one?
  Verified rendering, not "should work".) If unavailable, the fallback and what it costs in
  the user's terms ("loses the top bar").
- **Language/runtime** for a panel that polls two local HTTP APIs and draws a small UI:
  choose the one with the fewest new dependencies on this box. Name what is already
  installed and usable (GTK bindings? webview? anything?).
- **Distribution** — how is it started? Not at boot. A launcher entry, a script, a `.desktop`
  file? The minimum that satisfies "easily activate it".
- **State** — confirm the panel can be entirely stateless (read on open, poll while open).
- **Failure behaviour** — swap down, ComfyUI down, swap up but a model crashed. What does the
  panel show? This is the part panels usually get wrong.

## Rules

- No endpoint is "available" until it has been called and its response recorded.
- No dependency is "fine" until it is confirmed installed or its install cost is stated.
- Write down what is deliberately **excluded** and why. The exclusions are as load-bearing as
  the inclusions.
- When a capability would require perch to implement logic swap could own, mark it **rejected**
  and say why.

## Output

`research/capabilities.md` — one row per capability: what it is, which API, transcript
reference, panel-relevant or not. Plus a short "what a panel cannot show" section: the gaps
define the UI as much as the capabilities do.
