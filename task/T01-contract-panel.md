# T01 — contract, app skeleton, panel (Stage 1, part 1)

**Stage:** 1 — contract + UI against the mock (`task/integration-plan.md`)
**Source docs:** `specs/ui-design.md` (the design + contract), `specs/directives.md`,
`specs/ui-specialist-task.md` (contract definition), `task/integration-plan.md`
→ Practices.

## Objective

The perch package exists and runs: the snapshot/intent contract, the mock
provider, and the full popover panel per the approved design — every state
renderable, no networking. The tray comes in T02.

## Preconditions

- Decisions fixed in `specs/ui-design.md` → Intents (14 intents incl.
  `SwapStart()`/`SwapStop()` daemon lifecycle, `CancelJob(id)` and `Free()`)
  — the contract is frozen; do not redesign.
- Run environment note: **in agent-sandboxed shells, launch perch with
  `LD_LIBRARY_PATH` unset** (the sandbox's bundled libstdc++ breaks typelib
  loading). The user's session is unaffected. Record the run command in
  `docs/app.md`.

## Steps

1. [x] `perch/state.py` — snapshot types covering the full matrix: per-section
   reachable/unreachable, stale, paused (swap), idle/starting/ready/stopped,
   pending local actions, last-error slot; card-room reading with a
   "when read" field (the freshest-of-two pick needs it in T03/T05).
2. [x] `perch/intents.py` — the 14 typed intents, exact names from the design.
3. [x] `perch/provider.py` — the snapshot-source interface; `perch/provider_mock.py`
   — cycles the six render-matrix states automatically, `PERCH_MOCK_STATE`
   env override for forcing one (dev-only affordance).
4. [x] `perch/ui/` — `panel.py`, `card_room.py`, `lights.py`, `banners.py`,
   `section_swap.py`, `section_comfy.py`, `chips.py` per the design; real
   7-model inventory with per-type symbolic icons; use `widget.add_css_class`
   (the `get_style_context().add_class` form is deprecated since GTK 4.10).
   Each section carries the **power toggle** — one button slightly larger
   than the icon-buttons, Start when the server is down, Stop when it is
   running, emitting the matching lifecycle intent.
5. [x] `perch/app.py` + `perch/__main__.py` — Gtk.Application wiring, mock provider
   only; intents are received and logged, never executed.
6. [x] Start `docs/app.md` (Doc practice): run command, architecture so far,
   module map — updated by every later task.

## Acceptance

- `env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch` opens the panel with no
  services running.
- All six states of the render matrix (`specs/ui-design.md`) are reachable
  (cycle + env override) and visually correct against
  `specs/perch_approach_b_final_candidate.html`.
- Clicking any control logs the intent; wrong-state controls dim (~35%), never
  hide.
- `ui/` imports only `state`, `intents`, `provider` (directives + plan rules).

## Revert

New files only — delete the `perch/` package and the `docs/app.md` section
added by this task.

## Final Brief

**Landed:** the contract (`state.py`: `Snapshot` = `CardReading` +
`SwapSnapshot` + `ComfySnapshot`, immutable, covering the full matrix —
unreachable, stale, paused, pending local actions, last-error, and
`CardReading.read_at` for the T03/T05 freshest-of-two pick; `intents.py`:
the 14 intents with design-exact names), the push-based provider seam
(`provider.py`), the mock (auto-cycles the six states every 4 s,
`PERCH_MOCK_STATE` forces one — plus `comfy-starting`, a dev-only seventh
cell for the pending-action window), the full panel per the design
(card-room ring + usage bar, banners, both sections with power toggles,
pause/resume, chips with per-kind icons, expanders, dim-not-disable),
and `app.py`/`__main__.py` wiring with intents logged, never executed.
`docs/app.md` carries the run command, architecture, module map, and the
field→display contract index.

**Deviations from the plan tree (reasons):**
- `perch/ui/buttons.py` — shared flat icon-button helper; both sections need
  identical sizing + dim-not-disable behavior.
- `perch/ui/style.css` — the panel's custom CSS (lights, pulse, banners,
  chips, dimming); libadwaita tokens only.
- `perch/icons/` — three hand-drawn symbolic SVGs with no Adwaita
  equivalent (`perch-cpu-symbolic`, `perch-chat-symbolic`,
  `perch-embed-symbolic`); added to the icon-theme search path at startup.
  The session's active theme is Adwaita (verified), which has no CPU/chat/
  hierarchy symbols.
- `state.ComfySnapshot.last_error` — contract slot for T05's
  live-but-broken case (HTTP error from a running server ≠ stopped), so the
  contract does not need redesign then.

**System change (user-approved):** `python3-gi-cairo` 3.48.2-1 installed —
PyGObject's cairo bridge, required by the ring gauge's custom drawing.
Recorded in `docs/stack-and-deps.md`.

**Verified:** `env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch` opens the
panel on the live session with no services; all seven mock states run with
clean logs; the intent matrix was verified programmatically (down = only
Start enabled, ComfyUI unaffected; paused → `Resume()`; chips emit
`Preload`/`Unload` per state; disabled controls stay visible and log
"(disabled in this state)"); pixel analysis confirms the banners, the ring
arc scaling, stale dimming, and expand-to-dim behavior. Screenshots of all
states for visual review: `/tmp/perch-shots/` (against
`specs/perch_approach_b_final_candidate.html` — the eyeball check is the
user's). Handoff-critical facts for T02–T06 are in `task/notes.md`.
