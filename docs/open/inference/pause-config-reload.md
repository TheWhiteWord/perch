# Does swap's paused state survive a config reload?

**Category:** inference · **Status:** documented, not exercised

## Question

llama-swap v279 documents that a paused state survives a config reload and is
cleared by a restart. Never exercised on this machine.

## Why it now matters

The refresh decision is settled: the panel subscribes to swap's SSE stream.
If a config reload (e.g. `-watch-config`) were to drop the paused flag, a
panel that never reconnects its stream would show idle where the machine is
actually paused.

## How to settle

Start swap with `-watch-config`, pause, touch the config, and observe the SSE
`pauseChanged` / a subsequent request's 503. One probe on a scratch instance
suffices.

## Related

The panel consumes SSE (`task/integration-plan.md` → Stage 0 decisions), so
this governs whether the hub needs a periodic pause re-confirmation on
reconnect or can trust the stream indefinitely.
