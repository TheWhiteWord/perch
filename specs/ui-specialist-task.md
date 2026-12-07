# UI specialist task — design and build perch's panel

**Who this is for:** a UI specialist agent with full repo access, building perch's
interface. You design with freedom — this file constrains only what must not be
guessed wrong: the platform, the separation from backend work, and the shape of
your deliverable.

**What you do NOT do:** any networking, subprocess calls, or backend wiring.
You build the UI against a data contract (below) fed by mock data. The perch
team wires the live services in afterwards, using the same contract.

## Reading map (in this order — budget your context deliberately)

**Required — read fully, these are your design inputs:**

1. `docs/design-intent.md` — what perch is, what it refuses to be, success criteria.
2. `research/capabilities.md` — **your primary spec**: every capability the panel
   can show and do (Core vs Optional), what it *cannot* show (the gaps define the
   UI as much as the features), platform constraints, failure behavior table.
3. `specs/directives.md` — the engineering rules that bind the implementation,
   especially §1 (zero owned truth, pure presentation) and §2 (no speculative
   features).
4. `docs/stack-and-deps.md` — the chosen, verified stack. Non-negotiable.

**As needed:**

5. `docs/open/panel/*.md` — the open UI decisions (refresh strategy, GNOME tray
   activation, cancel button). Your mockups may propose answers; the user
   decides.
6. `docs/inference-plane.md` — context on what the machine actually runs (useful
   for realistic mock data and labeling).
7. `docs/llama-swap-api.md`, `docs/comfyui-api.md` — **reference only, for the
   backend team.** Do not design from these; `research/capabilities.md` already
   distills them. Consult only if you need to sanity-check a field shape.

**Ignore:** `docs/open/desktop/` and `docs/open/inference/` (machine-side
verifications, not UI concerns), `tests/` (live probes, nothing for you).

## Hard constraints

1. **Stack (verified, zero new packages):** system Python 3.12 + GTK 4.14 +
   libadwaita 1.5 via PyGObject 3.48.2. Tray icon via StatusNotifierItem over
   session D-Bus using `Gio` (hand-rolled, ~100 lines — no SNI library exists
   for this stack). **No pip packages, no JS, no Qt, no Electron.**
2. **Runtime:** PyGObject lives in system dist-packages — the app must run with
   `/usr/bin/python3`. Document the exact run command in the README you ship.
3. **Pure presentation:** UI components take read-only state and emit intents.
   Never an HTTP request, never a subprocess, never a URL built in UI code.
4. **Stateless rendering:** every frame is a fresh snapshot the UI receives.
   No caching, no "what's loaded" memory. Stale/disconnected is an explicit
   rendered state, never silence.
5. **Idle ≠ error:** every section must visibly distinguish `idle/empty`,
   `unreachable/error`, `stale`, and (swap) `paused`. The failure table in
   `research/capabilities.md` → Platform constraints is a render requirement,
   not a suggestion.
6. **Scope = decided capabilities only.** Build the Core rows of
   `research/capabilities.md`; include Optional rows at your design discretion;
   build nothing outside that inventory (its "deliberately excluded" list is
   final). No config flags, no settings panes, no speculative hooks.
7. **The two sections are independent:** swap down never blanks the ComfyUI
   section and vice versa. No shared mega-state; each section renders from its
   own snapshot type.
8. **Honesty labels:** "last job used X" (never "X is loaded"), "starting…"
   only for a start the panel itself initiated, per-model VRAM is never shown
   (only per-card totals — see capabilities → gaps).

## The backend boundary — the data contract

This is what makes your work wireable later. Define, in code, as the contract:

- **View structs** (one module, strictly typed, minimal fields): a **snapshot**
  type per section (`SwapSnapshot`, `ComfySnapshot`) + a global snapshot that
  pairs them. Each field must map 1:1 to a row in `research/capabilities.md`
  (which already names the upstream endpoint for every piece of data) — the
  backend team will implement exactly those mappings. The snapshot types must
  cover the full state matrix, including the *absence* cases: unreachable,
  stale, paused, idle-with-no-history, and a slot for **locally-initiated
  pending actions** (e.g. "ComfyUI starting…" — legitimate panel-own knowledge,
  not machine state).
- **Intents** (one module): every user action as a typed intent — preload
  model(id), unload model(id), unload all, pause, resume, cancel in-flight(id),
  ComfyUI start/stop/restart, manual free, open swap UI, open ComfyUI UI. The
  UI emits; it never executes.
- **A snapshot source**: one thin interface the UI consumes (e.g. a provider
  that produces snapshots on demand or pushes updates). Ship a **mock
  implementation** cycling through realistic states — including error and
  pause states — so the app runs standalone with zero services up. This mock is
  what the backend team replaces with live adapters; keep it the only seam.
- **Tray status** derives from the same snapshots (normal/attention/section-down).

Suggested layout (yours to refine, keep it small and cohesive):

```
perch/               # the python package
  __main__.py        # entry: builds app, wires mock provider
  state.py           # the view structs (the contract)
  intents.py         # typed user intents
  provider.py        # the snapshot-source interface
  provider_mock.py   # mock: cycles realistic states incl. failures
  ui/                # GTK/libadwaita views — pure presentation
  tray.py            # SNI item via Gio
```

The backend team will later add `providers/` (swap, comfy adapters) and intent
executors — nothing in your code should need to change for that.

## Phase A — mockups in chat first (no code committed)

Before any implementation, present **two to four distinct design approaches**
in chat. How you present each is your call — use whatever makes the design most
intuitive to evaluate: chat artifacts, wireframes, or small throwaway working
mockups you can run and iterate on. Nothing from this phase is committed to the
repo; Phase B is the only deliverable that lands.

Whatever the medium, each approach must communicate:

- the main states: normal, one section down, paused, model crashed
  (empty ≠ all-good), render in progress — including the tray icon/menu where
  applicable;
- the interaction story: what a click on each row/button does, what feedback
  appears, what the tray icon shows in each situation;
- your rationale in two or three sentences — what this approach optimizes
  (density? glanceability? minimal clicks?) and its cost;
- which open `docs/open/panel/` items your approach answers and how.

The user picks one (or a merge); you refine the chosen one in chat until
approved. Only then does Phase B start.

## Phase B — implementation as a repo patch

Output requirements (all must hold, or the patch comes back):

- **Deliverable:** complete new-file set, applyable to the repo as-is (full file
  contents per path preferred; a unified diff also accepted). Everything under
  `perch/` (new package), plus:
  - a `perch.desktop` launcher and session-autostart entry per
    `docs/stack-and-deps.md` → Distribution;
  - a short `perch/README.md` (or section in the root README proposal) with the
    exact run command and what is mocked;
  - updates to `docs/open/panel/*` **only as proposal notes** — do not mark any
    open item resolved; the user closes them.
- **Runs standalone:** `/usr/bin/python3 -m perch` must open the panel with the
  mock provider, no services running. This is the acceptance check.
- **Tray included:** SNI item implementing the verified surface (`Menu`
  property exposed — GNOME drops items without it — plus `Activate`; see
  `docs/stack-and-deps.md` → Top bar). It must degrade gracefully when no tray
  host is present.
- **No modifications to existing files** other than the docs additions listed
  above. No new dependencies. No tests (the `tests/` folder stays exactly as
  is — live probes only).
- **Directives compliance:** comments per §3 (why-not-what, no banners, no
  dead code); small cohesive files per §2. Expect review against
  `specs/directives.md`.
- **In your handoff message**, list: what each snapshot field displays, which
  capabilities row it maps to, and which intents exist — a one-screen index the
  backend team works from.

## Visual preferences and requirements

*(To be filled in by the user before or during Phase A — the specialist should
ask for these once, then design around them. Left deliberately blank.)*

- **Overall feel:** [to fill — e.g. minimal/information-dense vs spacious;
  playful vs utilitarian]
- **Dark/light:** [to fill — libadwaita follows system style by default]
- **Window model:** [to fill — e.g. single fixed window, popover-from-tray,
  both; resizable?]
- **Density and default size:** [to fill — target window dimensions, row
  height, how much fits at a glance]
- **Color language:** [to fill — any accent/semantic color expectations;
  otherwise libadwaita defaults]
- **Motion:** [to fill — animations welcome, or as static as possible]
- **Icons/illustration:** [to fill — symbolic icons only? any brand icon
  direction for the tray?]
- **Accessibility:** [to fill — minimum contrast, keyboard navigation, screen
  reader expectations]
- **Anything explicitly disliked:** [to fill — pet peeves, patterns to avoid]

## What happens after handoff (so you know where your work ends)

The perch team implements the live providers (llama-swap polling or SSE,
ComfyUI polling), the intent executors (HTTP and the comfy-cli subprocess for
the ComfyUI buttons), verifies against the real services, and resolves the
open panel items. None of that should require touching your UI code — if it
does, the contract above was violated on one side, and that is the first thing
review will check.
