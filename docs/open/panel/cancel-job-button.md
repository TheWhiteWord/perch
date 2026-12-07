# ComfyUI job-cancel button — in scope or not?

**Category:** panel · **Status:** scope question, never decided

## The capability

ComfyUI 0.34.2 exposes `POST /api/jobs/{id}/cancel` (source-verified; the jobs
API is live-verified in `docs/comfyui-api.md` — job ids, statuses, timings).
A "cancel current job" button would map 1:1 to it, satisfying the
directives' no-logic-leakage rule.

## Why it is not already in scope

No decision asks for it. Per the directives ("only build what is decided") it
was deliberately neither surveyed further nor proposed. `research/capabilities.md`
does not list it.

## To settle

A yes/no from the product owner. If yes: the panel reads the running job id from
`GET /api/jobs`, the button calls cancel; no other perch-side state needed.
If no: delete this file.
