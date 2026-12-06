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

## B. ComfyUI — visibility only

ComfyUI is supervised by systemd --user (`comfyui.service`), not swap: lifecycle is
`systemctl --user start/stop/is-active comfyui`, logs are `journalctl --user -u comfyui`.
Swap⇄ComfyUI VRAM coordination is the open OOM discussion — not here. The questions here:
**what perch can display**, and the two already-public control actions (start / stop).

| Area | Source | Question |
|---|---|---|
| Lifecycle | `systemctl --user is-active / show comfyui` | ActiveState + substate enough for a row? What do crash/restart cycles look like? |
| Logs | `journalctl --user -u comfyui -n N` | Cheap enough for a "why did it die" view? |
| Stats | `GET /system_stats` (direct `:8188`) | `vram_free` vs `torch_vram_free` — which honestly says "a checkpoint is loaded"? |
| Queue | `GET /queue` | `queue_running`, `queue_pending` shape |
| Jobs | `GET /api/jobs`, `/api/jobs/{id}` | Is there a current-job row worth showing? |
| Inventory | `GET /models`, `/object_info` | Would a panel ever show these, or is it noise? |
| Events | `GET /ws` | Progress events — worth a subscription, or is polling enough? |

**Critical unknowns:**

1. Can ComfyUI report **which checkpoint** it currently holds? If not, the panel can only
   show memory, not names — that changes what the UI can promise.
2. What does `systemctl --user show comfyui` expose cheaply (ActiveState, substate,
   ExecMainPID, NRestarts) — enough for a row without journal polling?
3. Cost of polling `/system_stats` and `/queue` while a panel is open.

Explicitly **out of scope**: `POST /free`, allocation contracts, and the swap⇄ComfyUI OOM
coordination — that is its own upcoming discussion. Keeping ComfyUI alive is systemd's
job and solved; `systemctl --user start/stop` are the only control actions here.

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
