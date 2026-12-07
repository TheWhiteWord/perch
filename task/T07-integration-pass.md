# T07 — integration failure-mode pass (Stage 4, part 1)

**Stage:** 4 — integration, packaging, closure (`task/integration-plan.md`)
**Source docs:** `specs/ui-design.md` (render matrix), `specs/directives.md`
§1 (fail open, explicit states), `research/capabilities.md` → failure table.

## Objective

Every cell of the render matrix verified against the live machine, both
services, in one pass — the panel never freezes, never lies, never conflates
idle with error.

## Preconditions

- T01–T06 merged (full app, live providers and executors).

## Steps

1. Run the matrix live, one cell at a time, recording what the panel shows:
   - swap idle / model loaded / preloading (preload via panel)
   - swap down (stop the daemon via the panel) — explicit unreachable, Start
     enabled and every other swap action disabled, ComfyUI unaffected;
     **start it back from the panel** → section live without restarting perch
   - paused (pause via panel) — banner, 503 on an external request; resume
   - model crashed — render the crash line from a real activity error (or
     force one on a scratch model if needed); never "all good"
   - stale card — both services idle → dimmed gauge
   - render running — queue dots, busy pulse, cancel works, last-job line
     after completion
   - ComfyUI down → stopped, Start enabled; panel-initiated start window
2. Failure behavior of perch itself: kill swap mid-SSE, kill ComfyUI
   mid-poll, pull the network path (unbind) — no freeze, no crash, states
   recover when services return.
3. Fix what the pass finds within this task if small; open a follow-up task
   file if not. Record outcomes in `docs/app.md` (verified behavior).

## Acceptance

- Every matrix cell matches the design's table.
- The panel survives every kill/restart without restarting perch.
- `idle/empty` is never rendered where `unreachable/error/paused` is true.

## Revert

None — verification pass; machine state (swap, ComfyUI) restored to running
or stopped as found.
