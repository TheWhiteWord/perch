# Should the comfy section show job progress?

**Category:** ui · **Status:** open — observed live 2026-12-07

## Question

While a ComfyUI job runs, the section shows the busy state (queue dots,
cancel available) but no progress: no step count, no percentage, no
elapsed time. Is that the right amount of information, or should a
running job surface progress?

## Why it matters

The panel's job is "what is running and how is it doing" — a long render
(a 60-step batch can run for minutes) currently looks the same at 5% and
at 95%. The user noticed this during the live README screenshot pass.

## How to settle

Check what ComfyUI actually exposes (`docs/comfyui-api.md`): the polled
`/api/jobs` envelope carries no step progress; step/ETA progress lives in
the `/api/events` SSE stream (and the websocket). If progress is wanted,
the provider must subscribe to `/api/events` while a job runs (or poll a
progress endpoint). Decide with the user: dots only (current), step
percentage, or elapsed time; then close this file either way.
