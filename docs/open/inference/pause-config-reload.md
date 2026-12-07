# Does swap's paused state survive a config reload?

**Category:** inference · **Status:** documented, not exercised

## Question

llama-swap v279 documents that a paused state survives a config reload and is
cleared by a restart. Never exercised on this machine.

## Why it matters

Panel pause-state fidelity. Pause is discoverable **only** through the SSE
`pauseChanged` replay — while paused, `/running` → `[]` and `/v1/models` → all
`unloaded`, identical to idle (verified 2026-12-07; no REST pause-state
endpoint exists). If a config reload (e.g. `-watch-config`) were to drop the
paused flag, a panel that never reconnects its SSE stream would show idle
where the machine is actually paused.

## How to settle

Start swap with `-watch-config`, pause, touch the config, and observe the SSE
`pauseChanged` / a subsequent request's 503. One probe on a scratch instance
suffices.

## Related

Only relevant if the panel subscribes to SSE at all —
`docs/open/panel/refresh-strategy.md` decides that first.
