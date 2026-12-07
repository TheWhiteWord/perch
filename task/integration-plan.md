# perch integration plan — build the UI, wire the backend

**What this is:** the master plan for turning the decided design into a working
app: the GTK UI built against the data contract with mock data, then the live
providers and intent executors wired in. A later process takes this plan,
verifies its assumptions, resolves the open decisions with the user, and
decomposes it into specific task files in this folder.

**How to read it:** §Practices binds all work. §Repo tree is the target
structure — deviations need a reason stated in the task. §Stages is the
implementation order; each stage ends runnable and committed, so work can stop
and resume at stage boundaries.

## Reading map (what governs this work)

| Doc | Role |
|---|---|
| `specs/directives.md` | Engineering rules — binding, all code |
| `specs/ui-design.md` (+ `specs/perch_approach_b_final_candidate.html`) | The decided design — visual source of truth |
| `specs/ui-specialist-task.md` | Contract definition and deliverable requirements |
| `research/capabilities.md` | What feeds every UI element (field → endpoint) |
| `docs/stack-and-deps.md` | The verified stack, runtime constraints |
| `docs/inference-plane.md` | The environment (paths, models, conventions) |
| `docs/llama-swap-api.md`, `docs/comfyui-api.md` | Backend reference — exact request/response shapes |
| `docs/open/` | Unresolved items this plan must close or route around |

The mockup HTML is a **design artifact, not code to port** — it is one file by
nature; the GTK implementation is modular per the tree below. Never a one-file
UI.

---

## Practices (binding)

`specs/directives.md` governs everything below; these are the additional
specifics this plan adds. They become standing practice once implementation
starts.

### Repo tree (target)

```
perch/                    the python package (runs on system python)
  __init__.py
  __main__.py             entry point: python3 -m perch
  app.py                  Gtk.Application: lifecycle, wires provider → UI + tray
  state.py                view structs — the snapshot types (the contract)
  intents.py              typed user intents (the contract)
  provider.py             the snapshot-source interface (the seam)
  provider_mock.py        mock: cycles the six states incl. failures
  ui/                     GTK/libadwaita views — pure presentation
    panel.py              popover composition (header, banners, sections)
    card_room.py          VRAM ring + usage bar widget
    lights.py             indicator light + busy pulse
    banners.py            unreachable / paused / crash banners
    section_swap.py       swap section: light, actions, models expander
    section_comfy.py      comfy section: light, queue dots, actions, "More"
    chips.py              model chip grid + per-type symbolic icon mapping
  tray.py                 SNI item over Gio: ring icon, Menu property, Activate
  providers/              live adapters — the backend team's half of the seam
    swap.py               swap HTTP client + parse → SwapSnapshot
    comfy.py              comfy HTTP client + parse → ComfySnapshot
  executors/              intent execution — HTTP and subprocess live here only
    swap.py               swap intents → swap API calls
    comfy.py              comfy intents → detached spawn / comfy-cli stop
assets/
  perch.desktop           launcher (deployed to ~/.local/share/applications)
  perch-autostart.desktop session autostart (deployed to ~/.config/autostart)
tests/
  unit/                   parser tests (see Test practice)
  inference/ , desktop/   unchanged — live probes, no automated suite
docs/
  app.md                  the app's own documentation (see Doc practice)
```

Modularity rules:

- One concern per module; if a file mixes I/O, transformation, and UI
  formatting, split it (directives §2).
- `ui/` never imports `providers/` or `executors/` — only `state.py`,
  `intents.py`, `provider.py`. `app.py` is the only place both halves meet.
- `providers/` never imports `ui/`. Each provider is independent and
  replaceable (no welding).
- Threading: the GTK main loop never blocks. HTTP and subprocess work run off
  the main thread; snapshots and action results are marshalled back via
  `GLib.idle_add`. Per-section timeouts, fail-open (directives §1).
- Locally-initiated pending actions ("ComfyUI starting…") are panel-own
  knowledge: they live in the provider hub, flow through the same snapshots,
  and are never UI-side bookkeeping.

### Test practice (new — extends `tests/README.md`)

- **What gets tests: nothing except the parse boundary.** The
  providers' payload→snapshot parsing is the only place where an upstream
  shape change breaks things silently, so it is the only place tests are
  strictly necessary. UI, tray, and executors are verified by running them.
- **How:** stdlib `unittest` — no new dependencies, no framework, no CI.
  Recorded real payloads (from `docs/` transcripts or captured live) are the
  fixtures; the test constructs the snapshot and asserts the fields the UI
  renders. No live service is needed to run them.
- **Where:** `tests/unit/`, named `test-(description).py`, run manually:
  `python3 -m unittest discover -s tests/unit`.
- **What does not get tests:** anything speculative, UI layout, mock provider,
  integration end-to-end. Live integration checks remain manual probes under
  `tests/inference|desktop/`, recorded per existing practice.
- A test is added when a parser lands, not retrofitted. If a parser is too
  trivial to be worth a test, it is too trivial to exist — inline it.

### Doc practice (new)

- **`docs/app.md` is the app's documentation**: what exists, how it works, how
  to run and install it — architecture, data flow, module map, the contract.
  Written in the present tense, about what *is*.
- **No historical narration:** docs never say "was", "became", "previously",
  "replaced" — git is the history. A doc change that describes a change has
  already failed; it should describe the result as if it had always been so.
- **No "what is not there" unless meaningful:** absences that shape behavior
  belong in docs (e.g. "per-model VRAM is not shown — no endpoint provides
  it"); absences that are just history ("X is no longer used") do not.
- **Maintenance is part of every task:** a task is not done until the docs
  match reality. Adding a module without its place in `docs/app.md` fails
  review.
- **Task files and open items are ephemeral:** when a task file in `task/`
  completes, its durable outcome folds into `docs/` and the file is deleted.
  Same for `docs/open/`: a resolved item is deleted, its outcome folded into
  the relevant doc. Git keeps the record.

### Repo maintenance

- One task → one commit (plus its doc/test updates). Minimum viable diff;
  no drive-by refactors; no touching unrelated files (directives §4).
- No dependencies are added to the app: system Python + PyGObject only. The
  existing `pyproject.toml`/`uv.lock` skeleton is repo tooling, not the app's
  runtime — the app must never require the uv venv.
- Nothing generated (`.pyc`, `__pycache__`, logs) is committed.
- All upstream API facts come from `docs/` and `research/`; nothing is
  implemented from memory of a doc (directives §4). Anything undocumented is
  flagged and verified live before use.

---

## Stages

### Stage 0 — verify and decompose (the later process)

Before any code: verify this plan's assumptions against the live machine,
resolve the open decisions with the user, then write the task files (one per
task, in `task/`, each with objective, steps, acceptance, revert).

**Assumptions to verify:**

- swap is up on `127.0.0.1:8080` and reports v279 (`GET /api/version`);
  the 7 models and groups match `docs/inference-plane.md` (`GET /v1/models`).
- `/api/events` SSE semantics as documented (on-connect replay order,
  `pauseChanged`) — the paused banner depends on them.
- ComfyUI launcher path and comfy-cli stop path behave as
  `docs/inference-plane.md` records (stop envelope, quiet-port exit code).
- System python sees `gi` with Gtk 4.14 / Adw 1.5 in the user's session, and a
  plain Adw window renders there (tray rendering is already verified; window
  rendering is assumed).

**Decisions (resolved with the user, closing their `docs/open/` files):**

1. Refresh strategy: **SSE primary** for swap state — one persistent
   `/api/events` connection (the paused banner is possible only through it),
   REST polling as reconnect backfill. Card gauge = **freshest of the two**
   device-wide readings (swap `/api/performance`, ComfyUI `vram_free`); stale
   only when both are blind. ComfyUI polling: 1 s while the panel is open,
   5 s while closed.
2. GNOME tray activation: **double-click only** — no D-Bus menu server. The
   `Menu` property is still exposed (as a minimal empty menu) because GNOME's
   host drops items without it.
3. Cancel-current-job: **in scope** — `CancelJob(id)` added to the contract.
4. Manual Free-VRAM button: **in scope** — `Free()` added to the contract
   (`POST /free`).
5. Parser unit tests: **confirmed** as written in Test practice.
6. Server start/stop buttons: **in scope** — the swap section gains
   `SwapStart()` (detached daemon spawn, the boot-time answer to "who starts
   swap") and `SwapStop()` (daemon kill); ComfyUI's start already shows when
   stopped. perch's *boot path* is unchanged — it still starts as an
   observer and never auto-starts a server; these are user-initiated
   buttons. The swap-startup open item is closed by this decision; its
   outcome lives in `docs/inference-plane.md` → Startup.

**Verification results:** the assumptions were checked live and hold —
recorded in the Stage 1–3 task files (SSE replay shape, environment caveats).
swap was down at check time (the persistent-start open item occurring in
practice) and is running again on `:8080`.

### Stage 1 — contract + UI against the mock

Build the app skeleton and every view, fed by the mock provider. No networking
exists yet.

- `state.py`, `intents.py`, `provider.py`, `provider_mock.py` — the contract,
  per `specs/ui-specialist-task.md`; snapshot types cover the full state
  matrix (idle, starting, ready, stopped, unreachable, stale, paused, pending
  local actions).
- `ui/` modules + `tray.py` + `app.py` + `__main__.py` — the decided design
  (`specs/ui-design.md`), real 7-model inventory, symbolic icons.
- The mock cycles the six states automatically (with an env-var override for
  forcing one state, dev-only).

**Acceptance:** `/usr/bin/python3 -m perch` opens the panel with no services
running; all six states of the render matrix are reachable and visually
correct against the mockup; intents are emitted and observable (logged), never
executed; tray icon renders with the `Menu` property present.

### Stage 2 — swap backend

- `providers/swap.py`: SSE `/api/events` as primary — the on-connect replay is
  a full snapshot and `pauseChanged` is the only paused surface; REST polling
  (`/running`, `/v1/models`, `/api/performance`, `/api/version`, activity for
  errors) as reconnect backfill. Parses into `SwapSnapshot` at the boundary;
  discards unused fields immediately.
- `executors/swap.py`: the swap intents as direct HTTP calls
  (`capabilities.md` → llama-swap capabilities table names each endpoint;
  preload = `GET /props?model=<id>` — ignore the child's 404 body), plus the
  daemon lifecycle: `SwapStart()` = detached spawn of the swap binary with
  the production config (verified stage 0) with a pending "starting…" window
  until `/health` answers; `SwapStop()` = resolve the `:8080` listener's pid,
  verify it is `llama-swap`, SIGTERM (never other swap instances — the
  `bella` one on `:8000`).
- `tests/unit/`: parser tests with recorded payloads.

**Acceptance:** against live swap — rows match `/running` truth; preload and
unload buttons act on the real service; start from the panel when the daemon
is down and stop when it is up (round-trip); paused renders as paused (not
idle); swap down renders as unreachable with ComfyUI unaffected; the crash
path shows the last error, never "all good"; stale card readings dim.

### Stage 3 — ComfyUI backend

- `providers/comfy.py`: poll `:8188` — port/`/system_stats` (running light,
  `vram_free`), `/queue` (depth dots), `/api/jobs` (current id, last job,
  honest labeling). 1 Hz is free (measured); 1 s while the panel is open,
  5 s closed.
- `executors/comfy.py`: start = detached spawn of `~/.local/bin/comfyui` with
  captured log; stop = venv comfy-cli `comfy stop --port 8188` (typed envelope
  surfaced to the UI); restart = stop + start; cancel =
  `POST /api/jobs/{id}/cancel`; free = `POST /free` (both per the contract,
  `specs/ui-design.md` → Intents). Pending-action window
  ("starting…", ~9–12 s) flows through snapshots.

**Acceptance:** against the live ComfyUI — start/stop/restart work end-to-end
including the quiet-port and untracked cases; last-job line matches
`/api/jobs`; ComfyUI down renders as a normal stopped state with Start enabled;
one section's failure never blanks the other.

### Stage 4 — integration, packaging, closure

- Full failure-mode pass on the real machine: swap down, ComfyUI down,
  crashed model, paused, stale idle, render running — every cell of the
  design's render matrix against live services.
- Tray verified in the user's active session (the existing probe pattern,
  `tests/desktop/`); `.desktop` + autostart entries deployed
  (`docs/stack-and-deps.md` → Distribution; deployment is manual on-machine).
- `docs/app.md` written to the Doc practice; every resolved `docs/open/`
  item closed (outcome folded, file deleted); task files cleaned; root README
  status updated.

**Acceptance (final):** the app runs from the session autostart as an
observer; closing it changes nothing about what is running; every action in
the panel is reproducible with `curl` / the CLI alone; the docs describe the
app as it is.
