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

1. [x] Run the matrix live, one cell at a time, recording what the panel shows:
   - [x] swap idle / model loaded / preloading (preload via panel)
   - [x] swap down (stop the daemon via the panel) — explicit unreachable, Start
     enabled and every other swap action disabled, ComfyUI unaffected;
     **start it back from the panel** → section live without restarting perch
   - [x] paused (pause via panel) — banner, 503 on an external request; resume
   - [x] model crashed — render the crash line from a real activity error (or
     force one on a scratch model if needed); never "all good"
   - [x] stale card — both services idle → dimmed gauge
   - [x] render running — queue dots, busy pulse, cancel works, last-job line
     after completion
   - [x] ComfyUI down → stopped, Start enabled; panel-initiated start window
2. [x] Failure behavior of perch itself: kill swap mid-SSE, kill ComfyUI
   mid-poll, pull the network path (unbind) — no freeze, no crash, states
   recover when services return.
3. [x] Fix what the pass finds within this task if small; open a follow-up task
   file if not. Record outcomes in `docs/app.md` (verified behavior).

## Acceptance

- Every matrix cell matches the design's table.
- The panel survives every kill/restart without restarting perch.
- `idle/empty` is never rendered where `unreachable/error/paused` is true.

## Revert

None — verification pass; machine state (swap, ComfyUI) restored to running
or stopped as found.

## Final Brief

**Done (live, 2026-12-07, user click-through).** Every render-matrix cell
verified against both services; perch survived every kill/restart without
an app restart; idle never rendered where error states were true.
Outcomes folded into `docs/app.md` → Verified behavior.

**Decisions (user)**: SwapStart gets the same zombie reaper as comfy
(applied, verified — no zombies under perch); no quit surface (hide-to-
tray + SIGTERM stands, verified); tray-degrade check skipped (code
parity per T02); the pass ran as user-clicks + agent-orchestration.

**Four fixes landed in-task** (all small, all verified live):
1. `app.py` — placement is a ~1.5 s re-issued XMoveWindow retry loop:
   on re-present after a hide GTK4 creates a fresh X window and mutter
   can apply its own (wrong-monitor) placement after a one-shot move —
   the first open after a hide reliably lost the race.
2. `tray.py` — signature quantized (arc 1%, tooltip 0.5 GiB): constant
   sub-jitter re-emitted NewIcon/NewToolTip and the tray hover/tooltip
   flickered even idle.
3. `ui/chips.py` — chips persist and update in place (model-set change
   is the only rebuild trigger): per-snapshot rebuilds flickered hover
   highlight + name tooltip.
4. `ui/banners.py` — banners ellipsize at panel width, full text on
   hover: a long crash message grew the window past the screen.

**Technique recorded for future failure-mode work**: the activity-error
surface is request-scoped — a mid-load child kill produces no crash line;
a scratch config entry (broken path) must sit in a group to be routable,
then one request → genuine 500 → crash line; revert + SIGHUP after.

**Not covered, with cause**: network-path unbind needs root (no
passwordless sudo) — equivalent blindness covered by external kills and
both-down states; Wayland placement guarded in code, unchecked (X11
session); stop-note envelope did not trigger live (comfy-cli verifies
perch-spawned processes — clean stops), its surface renders through the
same amber line as the live-but-broken cell, which was eyeballed with a
fake 500 holder on `:8188`. Machine restored: swap running, ComfyUI
stopped (as found), config reverted bit-identical, scratch entry gone.
