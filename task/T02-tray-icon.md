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

1. [x] `perch/tray.py` — SNI item hand-rolled on `Gio` (no SNI library exists for
   this stack): `RegisterStatusNotifierItem` with the watcher
   (`org.kde.StatusNotifierWatcher`), `Id`/`Menu` properties exposed,
   `Activate`/`SecondaryActivate`/`Scroll` handlers.
2. [x] The ring icon: SVG rendered per snapshot — arc = VRAM used of 16 GiB;
   color: danger = swap unreachable, warning = paused or crashed-empty,
   neutral otherwise; dim when the reading is stale. Redraw on snapshot
   updates only (no timer of its own).
3. [x] Degrade gracefully: no watcher on the bus → log once, panel still works.
4. [x] `docs/app.md` updated (tray module, activation semantics).

## Acceptance

- Icon renders in the top bar on the user's GNOME X11 session (user-confirmed;
   the established probe pattern, `tests/desktop/`).
- Double-click opens the panel; middle-click is wired (`SecondaryActivate`).
- Item survives >10 s (the Menu-property trap would have dropped it by then).
- App runs and the panel works with the watcher absent (no crash, no hang).

## Revert

Delete `perch/tray.py` and the `app.py` wiring lines; panel unaffected.

## Final Brief

**Landed:** `perch/tray.py` — the SNI item on `Gio`, following the verified
surface of `tests/desktop/test-tray-icon-render.py` exactly: bus name
`org.kde.StatusNotifierItem-perch` at `/StatusNotifierItem`,
`RegisterStatusNotifierItem` with the watcher, re-registration on
`NameOwnerChanged` (watcher restarts), `Menu` exposed as `/NO_DBUSMENU`
(the verified sentinel — avoids the silent-drop trap), `ItemIsMenu=False`,
double-click `Activate` and middle-click `SecondaryActivate` both present
the panel. The ring is drawn with cairo into ARGB32 `IconPixmap`s at 5
sizes (16–64) per snapshot — same geometry language as the panel ring
(viewBox 64, r=24, stroke 8, round caps), mockup palette (neutral white,
amber #fbb315, red #c83839), stale dim at 0.4 alpha; identical snapshots
are skipped (change signature), no timer of its own. `app.py`: hide-on-
close + `hold()` — closing the panel hides it, the app keeps observing;
SIGTERM/Ctrl+C is the stop path. Watcher absent → logged once ("tray: no
StatusNotifierWatcher — panel only"), registration auto-retries when it
appears.

**Deviation (reason):** the ring is cairo-rendered in-memory to
`IconPixmap` rather than written as SVG files for `IconThemePath` — same
vector output per snapshot, no temp files, no librsvg dependency, no
icon-cache staleness risk.

**Verified live (GNOME 46 X11, appindicator v58):** item appears in
`RegisteredStatusNotifierItems`; `Menu` = `/NO_DBUSMENU`; `IconPixmap`
serves 5 sizes; `ToolTip` tracks the live reading ("11.2 of 16 GiB" at
check time); bus-called `Activate`/`SecondaryActivate` return OK with the
panel present; item still registered and app alive after 12 s (past the
Menu-property drop window). Ring colors per state verified
programmatically (neutral/red/amber/dim). The no-watcher path is code-
parity with the probe's verified WATCHER_MISSING behavior (removing the
watcher needs a shell restart — not exercised this session).

**Open (flagged to T07/T08):** the design has no quit surface — closing
only hides to tray; SIGTERM works but is not user-facing. If a quit path
is wanted (e.g. middle-click-to-quit or a panel menu), it is a design
addition to decide before the integration pass.

**Post-review amendments (user, same session):** panel window placed
top-right under the bar next to the tray icon (XMoveWindow configure
request — the WM ignores `_NET_MOVERESIZE_WINDOW`, tested); the card-room
ring/usage-bar color rule amended: grey by default, yellow for active work
(render in progress or model loading) or >85% usage — recorded in
`specs/ui-design.md`; the "card reading stale" label is grey; the tray
ring stays as delivered (user-confirmed fine).
