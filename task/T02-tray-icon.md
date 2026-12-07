# T02 — tray icon: SNI ring gauge (Stage 1, part 2)

**Stage:** 1 — contract + UI against the mock
**Source docs:** `specs/ui-design.md` (tray ring, activation decision),
`docs/stack-and-deps.md` (SNI surface, verified click matrix, Menu-property
trap), `task/integration-plan.md` → Practices.

## Objective

The StatusNotifierItem tray icon: the VRAM ring gauge rendered live from
snapshots, registration robust on GNOME, activation per the decided
semantics.

## Preconditions

- T01 merged (snapshots flow; app runs).
- Decided activation: **double-click → `Activate` opens the panel; no D-Bus
  menu server** (`specs/ui-design.md` → GTK-port notes). The item must still
  expose a `Menu` property (minimal empty menu) — GNOME's host silently drops
  items without it.

## Steps

1. `perch/tray.py` — SNI item hand-rolled on `Gio` (no SNI library exists for
   this stack): `RegisterStatusNotifierItem` with the watcher
   (`org.kde.StatusNotifierWatcher`), `Id`/`Menu` properties exposed,
   `Activate`/`SecondaryActivate`/`Scroll` handlers.
2. The ring icon: SVG rendered per snapshot — arc = VRAM used of 16 GiB;
   color: danger = swap unreachable, warning = paused or crashed-empty,
   neutral otherwise; dim when the reading is stale. Redraw on snapshot
   updates only (no timer of its own).
3. Degrade gracefully: no watcher on the bus → log once, panel still works.
4. `docs/app.md` updated (tray module, activation semantics).

## Acceptance

- Icon renders in the top bar on the user's GNOME X11 session (user-confirmed;
   the established probe pattern, `tests/desktop/`).
- Double-click opens the panel; middle-click is wired (`SecondaryActivate`).
- Item survives >10 s (the Menu-property trap would have dropped it by then).
- App runs and the panel works with the watcher absent (no crash, no hang).

## Revert

Delete `perch/tray.py` and the `app.py` wiring lines; panel unaffected.
