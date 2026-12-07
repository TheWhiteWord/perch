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

## Final Brief

All steps and acceptance points verified live (2026-12-07), driven
end-to-end through the app's own dispatch
(`PerchApp._on_intent` → `_executor_for` → worker thread → executor),
which is exactly the path the panel buttons take.

**Delivered:** `perch/executors/swap.py` (eight intents, stdlib
HTTP + `subprocess`/`os` only), executor dispatch in `app.py`
(worker thread, only enabled intents), the pending start window
(`SwapProvider.set_pending` + `ProviderHub.set_swap_pending`), and
the `docs/app.md` executor map.

**Verified live:**

- `Preload` / `Unload` / `UnloadAll` act on the real service —
  `/running` confirms each transition; unload-all dropped the
  persistent `embedding` (preloaded first for the check).
- `PauseAll` → the paused state flows through the snapshot (banner
  data) and inference 503s with the exact paused body; `Resume`
  restores. Both in one pass.
- `SwapStop` → listener gone, daemon dead, panel `unreachable`, no
  model children; `SwapStart` → `Pending.STARTING` at click, cleared
  by the first `/health` answer, daemon re-spawned detached
  (`start_new_session`, output appended to the conventional
  `llama-swap.log`), panel `reachable` again.
- **Wrong-process refusal**: with a dummy `http.server` on `:8080`,
  `SwapStop` resolved its pid, saw a non-llama-swap cmdline and
  refused with a log line, leaving it alive. This is the mechanism
  that guarantees the `bella` swap on `:8000` is never touched
  (`:8000` was not in use during the pass; confirmed untouched).
- `OpenSwapUi` opens the session browser at `/ui` (308 → `/ui/`
  confirmed; xdg-open launched it).

**Design notes:** `SwapStart` re-checks `/health` before spawning
(guards the race where swap came back by click time) and uses
`start_new_session=True` — Python's `setsid`, no wrapper binary.
Executor failures need no reporting path: the provider's
activity/error poll surfaces them in `last_error` within seconds,
and the next snapshot reflects success. Executors log to stdout and
never touch UI state.

## Revert

Unwire executors in `app.py` (back to logging); delete `executors/swap.py`.
