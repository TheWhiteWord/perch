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

## Revert

Unwire executors (back to logging); delete `executors/comfy.py`.
