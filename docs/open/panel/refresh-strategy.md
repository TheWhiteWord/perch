# Refresh strategy — SSE push vs polling, and cadence

**Category:** panel · **Status:** UI design decision, not yet made

## The choice

Two viable refresh primitives, both verified and both cheap
(`research/capabilities.md`):

- **SSE `GET /api/events`** — one persistent connection; on connect replays a
  full snapshot (`modelStatus` with `readySince`/`uptimeMs`, current pause state,
  in-flight snapshot), then pushes live events. The *only* surface that can
  show paused-vs-idle.
- **Poll** `GET /running` + `GET /v1/models` (+ ComfyUI's three tiny endpoints)
  — a 1 Hz cycle costs ~2 ms/s of one core and a few KB/s (measured). Cannot
  show pause state.

## Open sub-questions

- SSE, polling, or a hybrid (poll + SSE only for pause/row updates)?
- Poll cadence while the panel window is **closed** vs **open** (the tray icon
  needs *some* cadence while closed — it is the at-a-glance surface).
- Does the tray icon use swap's `modelStatus`/`activity` SSE instead of its own
  polling?

## Constraints already fixed

- Stateless either way: no cache, no shadow truth; every render is a fresh
  snapshot; "stale/disconnected" is an explicit rendered state (`specs/directives.md`).
- ComfyUI's `/ws` adds only a free "queue changed" nudge — polling is sufficient
  there (`docs/comfyui-api.md`).

Belongs to the UI spec decision pass, alongside the row/section layout.
