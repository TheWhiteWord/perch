# T04 — swap executors + live actions (Stage 2, part 2)

**Stage:** 2 — swap backend
**Source docs:** `research/capabilities.md` (endpoint per action),
`docs/llama-swap-api.md` (control semantics, response shapes),
`specs/ui-design.md` → Intents.

## Objective

The six swap intents execute against the live service, off the main thread,
with typed results surfaced through snapshots.

## Preconditions

- T03 merged (snapshots flow).

## Steps

1. `perch/executors/swap.py` — stdlib HTTP, one function per intent:
   - `Preload(id)` → `GET /props?model=<id>` — **the load happens even when
     the child 404s the forwarded GET; ignore the body** (verified).
   - `Unload(id)` → `POST /api/models/unload/{id}` (plain `OK`, ~50 ms,
     non-blocking).
   - `UnloadAll()` → `POST /api/models/unload` — kills the persistent
     `embedding` too (the design already labels the button for this).
   - `PauseAll()` / `Resume()` → `POST /api/models/pause|resume`.
   - `OpenSwapUi()` → open `http://127.0.0.1:8080/ui` (system opener).
2. Execution results are reflected by the next snapshot (SSE pushes them);
   failures surface through the last-error slot (`{"src":"llama-swap"}`).
3. `docs/app.md` updated (executor map: intent → endpoint).

## Acceptance (live)

- Preload and unload via panel buttons act on the real service (verify with
  `/running`).
- Pause → the banner appears and inference 503s (round-trip verified in
  stage 0); Resume restores.
- Unload-all drops `embedding` as documented; the button label matches.
- Every action remains reproducible with `curl` alone.

## Revert

Unwire executors in `app.py` (back to logging); delete `executors/swap.py`.
