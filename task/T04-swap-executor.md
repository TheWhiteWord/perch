# T04 — swap executors + live actions (Stage 2, part 2)

**Stage:** 2 — swap backend
**Source docs:** `research/capabilities.md` (endpoint per action),
`docs/llama-swap-api.md` (control semantics, response shapes),
`docs/inference-plane.md` (swap binary/config paths),
`specs/ui-design.md` → Intents.

## Objective

The eight swap intents execute against the live service or the OS, off the
main thread, with typed results surfaced through snapshots — including the
daemon lifecycle buttons.

## Preconditions

- T03 merged (snapshots flow).

## Steps

1. `perch/executors/swap.py` — stdlib HTTP, one function per intent:
   - `SwapStart()` → detached spawn (`setsid`) of
     `/mnt/AI/AI_Runtimes/llama-swap/llama-swap -config config.yaml` from its
     directory, output captured to its conventional log; pending "starting…"
     state until `GET /health` answers (verified working in stage 0 — the
     exact spawn was executed then). Button enabled only when unreachable.
   - `SwapStop()` → resolve the `:8080` listener's pid (procfs or `ss`),
     verify the cmdline is `llama-swap`, SIGTERM. **Never match by name
     alone** — the `bella` script's swap on `:8000` must never be touched.
     Killing the daemon kills all inference with it (verified); in-flight
     requests truncate.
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
3. `docs/app.md` updated (executor map: intent → endpoint/mechanism).

## Acceptance (live)

- Start from the panel while the daemon is down → swap reachable, section
  live; Stop while up → unreachable state, all inference dead. Round-trip
  verified; the `bella` instance on `:8000` (if running) untouched.
- Preload and unload via panel buttons act on the real service (verify with
  `/running`).
- Pause → the banner appears and inference 503s (round-trip verified in
  stage 0); Resume restores.
- Unload-all drops `embedding` as documented; the button label matches.
- Every action remains reproducible with `curl` / the terminal alone.

## Revert

Unwire executors in `app.py` (back to logging); delete `executors/swap.py`.
