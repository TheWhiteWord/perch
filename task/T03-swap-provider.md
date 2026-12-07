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

## Final Brief

All steps and acceptance points verified live against the production
instance (2026-12-07, 14/14 parser tests green, no live service needed).

**Delivered:** `perch/providers/swap.py` (SSE primary + REST backfill +
5 s performance poll, stdlib only), `perch/provider_hub.py` (live swap
section, static mocked comfy, card passthrough), `PERCH_PROVIDER=mock`
provider switch in `app.py`, `tests/unit/` with recorded-payload
fixtures, `docs/app.md` + `tests/README.md` updates.

**Live findings that shaped the implementation:**

- **GPU monitor pause keeps frozen samples.** After the last model
  unloads, `/api/performance` still returns the GPU series with the
  last samples — `t` stops advancing. Absence of the series is *not*
  the stale signal; sample age is (staleness at >12 s, cadence 5 s).
  A reading's `read_at` is back-dated by its sample age so a frozen
  sample loses the freshest-of-two pick against T05's live source.
- **No SSE keepalive.** A healthy idle stream is silent, hits the 30 s
  read timeout and reconnects (~every 30 s while idle). Reachability
  is therefore arbitrated by the REST sweep only — a dropped stream
  never renders as unreachable, so no banner flash. The reconnect
  path doubles as the REST-only fallback (acceptance point 2).
- **Paused state during a silent window** is last-known until the
  replay corrects it: a pause initiated inside a ≤35 s
  stream-reconnect window shows its banner late. With the stream
  connected (the normal case) it is immediate (verified live:
  pause → banner data within one event).
- **Kind mapping** derives from `/v1/models` metadata (capabilities →
  TTS/ASR, `vision:true` → VISION, no metadata at all → EMBEDDING) —
  no hardcoded inventory.
- **`last_error` = activity rows only** (user decision): latest row
  with `error_msg` and status ≥ 500; paused refusals excluded (their
  live 503 rows are present in the log right now); child 404
  pass-throughs excluded (a `/props` preload 404s in the child's body
  — reconfirmed live during fixture capture). `logData` is not
  parsed (free-text; every real failure is a request and lands in
  activity).
- **`unittest` silently skips hyphenated test files** (0 tests, no
  error) — `tests/unit/` uses underscore names; noted in
  `tests/README.md`.
- `ui/card_room.py` guarded `total_gib == 0` (same as the tray) — a
  cold-start live provider emits 0/0 until the capacity is fetched.

**Verified live:** outside `/props` load appears without a click
(STARTING→LOADED in one event pair); pause/resume round-trip through
`pauseChanged`; SIGTERM of the `:8080` daemon → unreachable in ≤5 s
(comfy section unaffected); detached restart (`setsid …
-config config.yaml`, conventional log) → reconnected, rows and
version back. The `:8080` daemon currently running was spawned during
this verification with the exact T04 `SwapStart()` spawn.

**Fixtures:** `tests/unit/fixtures/` — live captures (idle + loaded
SSE replays, `/v1/models`, `/running`, activity, performance) plus
doc-transcript rows (broken-model 500, 503-paused body, child 404).

## Revert

Unwire the hub (one line in `app.py` back to mock); delete `providers/swap.py`,
`provider_hub.py`, `tests/unit/`.
