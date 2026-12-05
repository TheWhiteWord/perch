# Phase 1 — research brief: what can perch actually see and do?

**Purpose:** perch's whole design depends on what the two APIs expose. This phase answers
that by **testing**, not by reading. Anything not executed against a live service is marked
unverified and may not be used as a design assumption.

**Runs after** phase 0's gate (Task 7): one swap instance owning every process.

**Deliverables:** `research/llama-swap-api.md`, `research/comfyui-api.md`,
`research/stack-and-deps.md`, and the capability inventory that feeds the UI brief.

## Method

For every endpoint: call it, record the request, the exact response shape, the status codes,
and what happens when the thing it reports is absent. A doc quote is not evidence; the
transcript is.

---

## A. llama-swap — every action available

Enumerate exhaustively from v279's own `/ui` + docs, then **call each one** against the live
instance. For each, decide: useful for a panel, useful only for the agent, or noise.

Known candidates to verify (do not treat as complete):

| Area | Candidate | Question for the panel |
|---|---|---|
| State | `GET /running` | What exactly is in a record? Enough to render a row? |
| State | `GET /v1/models` | Does it include unlisted/loaded state? |
| State | `GET /api/profiles` | Do profiles matter to a human? |
| Metrics | `GET /api/performance` | Series per device/metric — what's the granularity, retention, `?after=` semantics? |
| Metrics | `GET /metrics` | Prometheus — richer than `/api/performance`? Worth scraping? |
| Control | `POST /api/models/unload[/:id]` | Does it block? What if not running? |
| Control | `POST /api/models/pause` / `resume` | What does pause mean for in-flight requests? |
| Control | `GET /ui` | Is swap's own UI better than anything perch would build? |
| Config | reload / `on_startup` | Can perch trigger a reload? Is that wanted? |
| Logs | any endpoint? | If not, how does a panel show why a model failed to start? |

**Critical unknowns to settle here:**

1. Does swap route non-chat paths (`/v1/audio/speech`, `/v1/audio/transcriptions`) to models,
   or only OpenAI chat/embeddings? Determines whether audio can live under swap at all.
2. Can swap *start* a model on demand without a request to it (a preload call), or is every
   load request-triggered?
3. What does `/running` show for a `cmd`-spawned process that is up but has no model loaded
   (ComfyUI idle)? Is it distinguishable from loaded?
4. Does `/api/performance` see VRAM consumed *inside* a child process (ComfyUI's checkpoints)
   or only its own model loads?
5. Failure surface: what does swap return when a model's `cmd` fails, and is it readable from
   an endpoint?

## B. ComfyUI — every action available

Same method, against a live ComfyUI 0.34.2. Already located in source, all to be *tested*:

| Area | Endpoint | Question |
|---|---|---|
| Stats | `GET /system_stats` | `vram_free` vs `torch_vram_free` — which is the honest "checkpoint loaded" signal? |
| Queue | `GET /queue` | `queue_running`, `queue_pending` shape |
| Jobs | `GET /api/jobs`, `/api/jobs/{id}`, `POST /api/jobs/{id}/cancel` | Full lifecycle for a panel row? |
| History | `GET /history[/{id}]` | Needed, or noise? |
| Control | `POST /free` | Real release timing when idle (worker wake ≤10 s) |
| Control | `POST /interrupt`, `POST /queue` (clear/delete) | Cancel semantics |
| Inventory | `GET /models`, `/models/{folder}`, `/object_info` | Would a panel ever browse these? |
| Observability | `GET /ws` | Progress events — worth subscribing? |

**Critical unknowns:**

1. **Start/stop without a model** — confirm a bare ComfyUI with no prompt holds no checkpoint
   (`torch_vram_free` ≈ 0) and that a panel can show this distinctly from "loaded".
2. `/free` when *idle* — does it release, and how soon? (Source reading says the idle path
   reads the flag; verify on the live service.)
3. Can ComfyUI be asked what checkpoint it currently holds? If not, the panel can only show
   memory, not names — which changes what the UI can promise.
4. Cost of `/ws` and `/api/jobs` polling — measurable overhead for a background panel?

## C. Stack and integration

Answer with a recommendation and its cost, not a survey:

- **Top bar on GNOME 46 / X11** — what is actually available? (Extension needed? Which one?
  Verified rendering, not "should work".) If unavailable, what is the fallback and what does
  it cost in the user's terms ("loses the top bar")?
- **Language/runtime** for a panel that polls two local HTTP APIs and draws a small UI:
  choose the one with the fewest new dependencies on this box. Name what is already
  installed and usable (GTK bindings? webview? anything?).
- **Distribution** — how is it started? Not at boot (the user was explicit). A launcher entry,
  a script, a `.desktop` file? What is the minimum that satisfies "easily activate it".
- **State** — confirm the panel can be entirely stateless (read on open, poll while open).
  If any state is needed, justify it.
- **Failure behaviour** — swap down, ComfyUI down, swap up but model crashed. What does the
  panel show? This is the part panels usually get wrong.

## Rules for this phase

- No endpoint is "available" until it has been called and its response pasted in.
- No dependency is "fine" until it is confirmed installed or its install cost is stated.
- Anything the old Toolbox already does that is *not* reimplementing swap/ComfyUI is a
  candidate to port — list it, but do not design it here.
- Write down what is deliberately **excluded** and why. The exclusions are as load-bearing as
  the inclusions.

## Output

`research/capabilities.md` — the single inventory the UI specialist receives. One row per
capability: what it is, which API, verified transcript reference, and whether it is
panel-relevant. Plus a short "what a panel cannot show" section, because the gaps define the
UI as much as the capabilities do.
