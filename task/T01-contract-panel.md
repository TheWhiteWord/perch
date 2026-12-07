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

1. `perch/state.py` — snapshot types covering the full matrix: per-section
   reachable/unreachable, stale, paused (swap), idle/starting/ready/stopped,
   pending local actions, last-error slot; card-room reading with a
   "when read" field (the freshest-of-two pick needs it in T03/T05).
2. `perch/intents.py` — the 14 typed intents, exact names from the design.
3. `perch/provider.py` — the snapshot-source interface; `perch/provider_mock.py`
   — cycles the six render-matrix states automatically, `PERCH_MOCK_STATE`
   env override for forcing one (dev-only affordance).
4. `perch/ui/` — `panel.py`, `card_room.py`, `lights.py`, `banners.py`,
   `section_swap.py`, `section_comfy.py`, `chips.py` per the design; real
   7-model inventory with per-type symbolic icons; use `widget.add_css_class`
   (the `get_style_context().add_class` form is deprecated since GTK 4.10).
   Each section carries the **power toggle** — one button slightly larger
   than the icon-buttons, Start when the server is down, Stop when it is
   running, emitting the matching lifecycle intent.
5. `perch/app.py` + `perch/__main__.py` — Gtk.Application wiring, mock provider
   only; intents are received and logged, never executed.
6. Start `docs/app.md` (Doc practice): run command, architecture so far,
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
