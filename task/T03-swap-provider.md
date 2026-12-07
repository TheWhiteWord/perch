# T03 — swap provider: SSE + parser tests (Stage 2, part 1)

**Stage:** 2 — swap backend (`task/integration-plan.md`)
**Source docs:** `research/capabilities.md` (endpoints per capability),
`docs/llama-swap-api.md` (exact shapes, SSE envelope, error states),
`task/integration-plan.md` → Practices (threading, test practice).

## Objective

Live swap state flows into the panel: an SSE-driven provider with REST
reconnect backfill, parsed at the boundary into `SwapSnapshot`, with parser
unit tests.

## Preconditions

- T01/T02 merged. swap running on `127.0.0.1:8080` (if down: start per
  `docs/inference-plane.md`; note it in the task record).
- Verified shape facts (stage-0, production instance): SSE on-connect replay
  order is `modelStatus` (all models incl. `state:"stopped"`) → `uiConfig` →
  `profileChanged` → `pauseChanged` → `inflight`; the envelope's `data` field
  is a **JSON string inside JSON (double parse)**; `modelStatus`'s inner
  payload is a **list** of model records (`{id, name, description, state,
  unlisted, peerID, …}`).

## Steps

1. `perch/providers/swap.py` — stdlib HTTP only (`urllib`, threads):
   - **Primary: SSE `GET /api/events`.** One background connection; on
     connect, the replay gives the full snapshot; `modelStatus`,
     `pauseChanged`, `inflight` events update it; `logData`/`activity` feed
     the last-error slot.
   - **Backfill: REST** (`/running`, `/v1/models`, `/api/version`,
     `/api/metrics/activity` for errors) on connect, reconnect, and as a
     watchdog if the stream is silent.
   - `/api/performance` GPU mem (used/total + sample time) for the card
     gauge — its own small poll (5 s), tagged with when it was read.
   - Parse at the boundary into `SwapSnapshot`; discard unused fields
     immediately; every swap-side error recognized by `{"src":"llama-swap"}`.
   - Snapshots marshalled to the main loop via `GLib.idle_add`; per-section
     timeouts; connection loss → explicit `unreachable`, never "idle".
2. `perch/provider_hub.py` (tree addition, reason: the plan's `provider.py`
   is the interface; the live hub combines section snapshots into the global
   snapshot and will own the freshest-card pick once T05 lands). For now:
   swap section + swap's card reading; comfy section stays mocked.
3. `tests/unit/` — parser tests per the plan's test practice: recorded real
   payloads (the SSE replay, `/running`, `/v1/models`, a 503-paused body, an
   activity error row) as fixtures; assert the exact fields the UI renders.
   Run: `python3 -m unittest discover -s tests/unit`. Update `tests/README.md`
   with the `unit/` category.

## Acceptance

- Panel (hub-wired) matches live truth: model rows/states equal `/running` +
  `/v1/models`; a model loaded from outside the panel appears without a click.
- Pause (verified round-trip in stage 0) renders the paused banner; REST-only
  fallback also works after a forced reconnect.
- swap stopped mid-run → explicit unreachable banner, ComfyUI section
  unaffected, reconnect on restart.
- Parser tests pass without any live service.

## Revert

Unwire the hub (one line in `app.py` back to mock); delete `providers/swap.py`,
`provider_hub.py`, `tests/unit/`.
