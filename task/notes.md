# Task notes — critical findings, deviations, handoff facts

Per-task entries for whatever later tasks need to know. Keep entries short
and place them under the task(s) they affect.

## T02 — tray icon (done; notes for what follows)

- Close-to-tray implemented: `window.connect("close-request")` → hide +
  return True; `app.hold()` keeps the app alive; `TrayItem` in `tray.py`
  (bus name `org.kde.StatusNotifierItem-perch`). Activate and
  SecondaryActivate both present the panel.
- The tray ring colors derive from the same snapshot rules the panel
  light uses (danger = unreachable, warning = paused/crashed-empty,
  neutral otherwise, dim when stale) — T03/T05 providers only feed
  snapshots; no tray-side logic needed.
- X-level `XGetImage` reads ARGB redirected windows as empty — judge the
  shell rendering on the composited screen, not via XGetImage.

## T07 / T08 — integration pass, packaging

- **No quit surface exists in the design**: closing the panel hides to
  tray; SIGTERM is the only stop path. If a user-facing quit is wanted,
  it is a design addition to decide before the T07 pass (see the T02
  Final Brief).
- The tray degrades but the degrade path (watcher absent) was verified by
  code parity with `tests/desktop/test-tray-icon-render.py`, not live this
  session — the T07 failure pass can cover it if it wants the watcher
  gone for a moment.
- **Window positioning is X11-only**: GNOME's WM ignores
  `_NET_MOVERESIZE_WINDOW` (tested live) but honors an `XMoveWindow`
  configure request on the client — that is how `app.py` places the panel
  top-right. On Wayland the compositor positions (guarded in code); a
  Wayland session check should cover placement during the T07 pass.

## T03 / T05 — providers

- `provider.Provider` is **push-based**: `start(on_snapshot)` /
  `stop()`; the callback must fire on the GTK main thread — background
  threads marshal via `GLib.idle_add` (plan → Practices, threading).
- `ComfySnapshot` has a `version` field (added with the comfy logs
  disclosure): T05 fills it from `/system_stats` → `comfyui_version`
  (None when stopped). The comfy logs-link emits the existing
  `OpenComfyUi()` — no new intent.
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
