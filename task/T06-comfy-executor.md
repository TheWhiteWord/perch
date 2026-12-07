# T06 — ComfyUI executors: lifecycle, cancel, free (Stage 3, part 2)

**Stage:** 3 — ComfyUI backend
**Source docs:** `research/capabilities.md`, `docs/comfyui-api.md`
(lifecycle transcripts, stop envelope), `docs/inference-plane.md`
(mechanism), `specs/ui-design.md` → Intents.

## Objective

The five ComfyUI intents execute for real: start/stop/restart via the decided
mechanism, cancel-current-job, and the manual free — with the pending-action
window flowing through snapshots.

## Preconditions

- T05 merged (provider supplies current job id, running state).
- Mechanism (decided + verified): start = `setsid`-detached spawn of
  `~/.local/bin/comfyui`, output captured to a log; stop = the comfy-mcp
  venv comfy-cli (`VIRTUAL_ENV=/home/davide/.local/share/comfy-mcp`,
  `/home/davide/.local/share/comfy-mcp/bin/comfy stop --port 8188`) — quiet
  port → `port_not_listening` exit 1 (stage-0 verified on this box);
  non-ComfyUI holder → `unverified_process` refusal.

## Steps

1. `perch/executors/comfy.py` — subprocess work off the main thread:
   - `ComfyStart()` → detached spawn + log capture; pending-action state
     ("starting…") entered immediately, cleared when the port answers
     (expect ~9–12 s; port and first `/system_stats` 200 land together).
   - `ComfyStop()` → the comfy-cli call; the typed JSON envelope (stdout) is
     surfaced: `port_not_listening` and `unverified_process` render as exact
     button feedback, not spinners.
   - `ComfyRestart()` → stop, then start.
   - `CancelJob(id)` → `POST /api/jobs/{id}/cancel` (live behavior
     unsurveyed — verify during acceptance; endpoint is source-verified).
   - `Free()` → `POST /free {"unload_models": true, "free_memory": true}`;
     release is async — the button's success state is "requested", and the
     gauge update comes from the provider.
   - `OpenComfyUi()` → open `http://127.0.0.1:8188` (system opener); disabled
     while stopped.
2. Pending actions live in the hub (panel-own knowledge), never in UI
   bookkeeping; one shared pending slot per section.
3. `docs/app.md` updated (executor map).

## Acceptance (live)

- Start/stop/restart from the panel work end-to-end; the stop button on a
  quiet port gives the exact `port_not_listening` feedback; starting and
  stopping by hand mid-session is covered by the same mechanism.
- The "starting…" window shows only for panel-initiated starts.
- Cancel during a real render stops that job (verify; if the live behavior
  differs from source, record it in `docs/comfyui-api.md`).
- Free after a render drops the card usage within a few cadence ticks.
- Every action reproducible from a terminal alone.

## Final Brief

All steps and acceptance points verified live (2026-12-07), first
headless through the exact functions `app.py` wires
(`tests/inference/test-t06-executor-live.py`), then user-visible in
the panel: full click-through confirmed (Start → "starting…" → live;
open-UI → browser tab; Stop → stopped).

**Delivered:** `perch/executors/comfy.py` (start/stop/restart/cancel/
free/open-UI/open-log, plus the typed-envelope parser), the hub hooks
(`set_comfy_pending`, `set_comfy_note`, `set_comfy_start_log`), app
dispatch for all six comfy intents, and the user-decided contract
growth: `ComfySnapshot.start_log` + `OpenComfyLog()` + the "start log"
link in the comfy logs disclosure (the confirmed T04 split — a failed
panel-initiated start now surfaces there and opens the captured file).
Envelope parser tests (4 recorded envelopes).

**Verified live:**

- Start: pending window at click, cleared on the first
  `/system_stats` 200 (~9–12 s); "starting…" only ever shown for a
  panel-initiated start (only the executor sets it).
- Stop: quiet port → exact `port_not_listening` feedback rendered in
  the section; a scratch non-ComfyUI holder on `:8188` →
  `unverified_process` refusal, holder left alive.
- Restart: stop + start round-trip; a `unverified_process` refusal
  skips the start (spawning into a held port would only fail).
- Cancel mid-render (20-step 1024×1024): `200 {"cancelled": true}`,
  terminal status `cancelled` — live behavior recorded in
  `docs/comfyui-api.md` → Cancel + free (was source-only).
- Free after a render: release 7.10 → 0.75 GiB in ~1 s (latency
  measured; the oom-guard open item's latency question closed).
- Failed start into a held port: 30 s timeout → the captured log
  (`~/.local/state/perch/comfyui.log`) linked from the logs
  disclosure; the bind error is in the file; cleared by the next
  successful start.
- Every action reproducible from a terminal alone (the probe uses
  exactly the curl/CLI equivalents).

**Critical finding, fixed (recorded in `docs/comfyui-api.md` and
`task/notes.md`):** a ComfyUI spawned by a living parent that never
reaps stays a zombie after the stop, and comfy-cli's pid-death check
then reports `stop_failed` for a stop that worked. The start executor
runs a daemon `Popen.wait()` reaper — re-verified clean. T04's
`SwapStart` carries the same unreaped pattern (harmless there,
nothing verifies swap's pid death, but one zombie accumulates per
swap lifecycle); T07 can apply the same two-line fix or accept it.

**Environment:** left as found — ComfyUI stopped (user's final Stop
click), GPU 479 MiB, probe outputs cleaned; the panel keeps running
with the full executor wiring.

## Revert

Unwire executors (back to logging); delete `executors/comfy.py`.
