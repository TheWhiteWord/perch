# Task notes — critical findings, deviations, handoff facts

Per-task entries for whatever later tasks need to know. Keep entries short
and place them under the task(s) they affect.

## T02 — tray icon

- Closing the panel window currently **quits the app** (Gtk.Application
  default: last window gone → run() returns). When the tray lands, switch
  to hide-on-close + `app.hold()` so the SNI item survives with the window
  hidden; Activate toggles window visibility.
- The window shell (user-reviewed) is undecorated with a transparent
  background: the panel draws itself as a translucent rounded card
  (`ui/style.css` `.panel`; alpha 0.85). A floating close X (top-right,
  `app.py` overlay) stays the window's only chrome — the tray's Activate
  shows/hides this same window. Note: X-level `XGetImage` reads such ARGB
  redirected windows as empty; judge rendering on the composited screen,
  not via XGetImage.
- The panel is plain window content (`Panel` widget in a 348px
  `Gtk.ApplicationWindow`) — reuse it as the Activate target; nothing in
  `ui/` assumes a popover mechanism.
- The ring's geometry/color rules live in `perch/ui/card_room.py`
  (`_draw_ring`): arc = used/total, amber past 85%, opacity 0.35 when
  stale, neutral otherwise. The tray SVG should mirror those rules exactly
  (they come from the design's render matrix).

## T03 / T05 — providers

- `provider.Provider` is **push-based**: `start(on_snapshot)` /
  `stop()`; the callback must fire on the GTK main thread — background
  threads marshal via `GLib.idle_add` (plan → Practices, threading).
- `CardReading.read_at` is `time.monotonic()` seconds — the freshest-of-two
  pick compares readings by it. The hub (not the UI) merges.
- Swap rendering rules the UI applies (from the design, in
  `ui/panel.py` / `ui/section_swap.py`): `reachable=False` → red banner,
  power toggle shows Start, every other swap control dimmed; `paused` →
  amber banner + Resume button (paused=True implies reachable);
  `last_error` renders as the amber crash line **only when no model is
  loaded** (empty is never all-good).
- `ComfySnapshot.last_error` exists for the live-but-broken case (HTTP
  error from a running server ≠ stopped). ComfyUI refused connection →
  `running=False`, plain stopped state — not an error.
- Mock truth table: `perch/provider_mock.py` (VRAM numbers stand in for the
  two live sources; `crash` state exercises both-blind → stale).

## T04 / T06 — executors

- Intents arrive at `PerchApp._on_intent(intent, enabled)`. The UI already
  filters wrong-state clicks: they arrive with `enabled=False` and are
  only logged. Executors must receive **only enabled=True** intents.
- Pending windows ("starting…") are provider/hub-side knowledge: set
  `state.Pending.STARTING` on the section snapshot and clear it when the
  service answers; the UI renders it and never invents it.
- Intent logging format: `intent: Preload('embedding')` (see
  `intents.py::_Intent.__str__`).

## All tasks — environment

- **`python3-gi-cairo` is required** for any cairo-based custom drawing
  (PyGObject's cairo bridge). Installed 3.48.2-1, user-approved, recorded in
  `docs/stack-and-deps.md`. Without it, `DrawingArea` draw funcs raise
  "Couldn't find foreign struct converter for 'cairo.Context'".
- Launch perch in agent-sandboxed shells with
  `env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch` (bundled libstdc++
  breaks typelib loading); the user's own session is unaffected. Confirmed
  live in T01 on display :1.
