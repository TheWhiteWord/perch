# Task 2 — ComfyUI: display + lifecycle (live API and mechanism survey)

**Source:** `PHASES/PH-1/phase-1-research.md` → §B
**Related specs:** `specs/directives.md`, `docs/design-intent.md`, phase-0 notes Task 4
(lifecycle decision), Task 1 (`research/llama-swap-api.md`)

## Objective

Live-verify, against a real ComfyUI instance on this machine, the two things the panel
needs for its ComfyUI row:

1. **Display** — which endpoints can feed a row (state, stats, queue, jobs, inventory,
   events), with exact request, response shape, status codes, and absent/error behaviour.
2. **Lifecycle** — the decided mechanism, executed for real: start = spawn
   `~/.local/bin/comfyui` detached with captured output; stop = venv comfy-cli's
   `comfy stop --port 8188`; restart = stop + start. Verify each behaves as decided.

Answers §B's three critical unknowns. Evidence is the transcript, not a doc quote.

**Deliverable:** `research/comfyui-api.md` — readable, essential, transcript-backed.

## Preconditions and environment notes

- [x] Machine state checked before starting: ComfyUI down (`:8188` closed, no
      `main.py` process), swap down, GPU idle (553 MiB / 16 GiB), only the two known idle
      comfy-mcp wrapper processes. Nothing on the box gets disturbed by the survey.
- [x] Installed ComfyUI is **0.34.2** (`comfyui_version.py`), Easy-Install layout at
      `/media/theww/AI/ComfyUI-Easy-Install/ComfyUI`; launcher `~/.local/bin/comfyui`
      = embedded python `main.py --preview-method auto --fast-disk`.
- [x] venv comfy-cli confirmed: `comfy stop --port` exists (identity-proofs the port
      holder, refuses anything not positively ComfyUI) plus `--dry-run`.
- [x] Route inventory taken from the installed 0.34.2 source (`server.py` — 27 routes;
      `app/` — settings, users, `/experiment/models*`), not from memory or upstream docs.

## Scope decisions (contradictions resolved, recorded)

- [x] §B's table rows "OOM guard pre/post" and "Manual free" vs the same section's
      *explicitly out of scope* (`POST /free`, allocation contracts, OOM coordination):
      resolved as **not re-tested here**. The pre-guard questions were answered live in
      T1 (unload non-blocking ~50 ms; in-flight streams get a 503 frame; persistent
      `embedding` not spared). The `/free` async release latency stays in
      `research/README.md` → unverified, deferred to the OOM-coordination task.
- [x] "UI-on-start" row: the desktop window (`run_comfyui_desktop.sh --remote`) was
      verified in phase 0 — pywebview view of the same server, close ≠ stop. Not
      re-opened on the user's desktop; only the **ready signal** question is tested.
- [x] No `/health` route exists in ComfyUI 0.34.2 (source-verified) — liveness must be
      the port check or `/system_stats`; recorded as a finding, not a blocker.

## Method

- Start ComfyUI exactly as perch's button will: spawn the launcher **detached**
  (`setsid`), stdout/stderr captured to a log; verify it survives the spawning shell;
  measure spawn → ready.
- Ready signal: compare TCP-port-open time vs first `GET /system_stats` 200.
- Display survey while up (idle): every candidate endpoint called once, responses
  recorded (full for small payloads, shape + size for large ones).
- Checkpoint question: load a real checkpoint via a minimal `POST /prompt` graph
  (tiny 1-step render), observe `/queue`, `/api/jobs`, `/system_stats` and the
  introspection endpoints during and after the load, then unload cleanly.
- Lifecycle: stop via `comfy stop --port 8188` (kills this untracked instance?), stop
  again while quiet (exit code + output), plain `comfy stop` against untracked
  (refusal expected), `--dry-run`, and identity-proof refusal against a scratch
  non-ComfyUI server on `:8188`.
- Polling cost: latency + payload size for `/system_stats` and `/queue`, repeated.
- Clean up: ComfyUI stopped, scratch server gone, ports free, GPU back to idle.

## Display endpoints (each called live; verdict: panel-relevant or noise)

- [x] `GET /system_stats` — full shape; `vram_free` vs `torch_vram_free` idle vs
      checkpoint-loaded (which honestly says "a checkpoint is loaded"?)
- [x] `GET /queue` — idle shape; running/pending shape during the test job
- [x] `GET /api/jobs`, `GET /api/jobs/{id}` — is there a current-job row worth showing?
- [x] `GET /models`, `GET /models/{folder}`, `GET /experiment/models`,
      `GET /experiment/models/checkpoints` — disk inventory; does anything report the
      **loaded** checkpoint? (critical unknown 1)
- [x] `GET /object_info` — size/latency only; verdict expected: noise for a panel
- [x] `GET /history`, `GET /history/{prompt_id}` — recent outputs; verdict
- [x] `GET /features`, `GET /embeddings`, `GET /settings` — verdicts
- [x] `GET /ws` — connect, record which event types arrive (status/progress/…),
      idle vs during-job; subscription vs polling verdict
- [x] Unknown path — 404 shape recorded

## Lifecycle mechanism (executed for real)

- [x] Start: detached spawn, log capture works, process survives spawning shell,
      startup time measured
- [x] Ready signal: port-open vs `/system_stats` 200 — which is the reliable "up"
- [x] Stop: `comfy stop --port 8188` against the **manually-started** instance —
      killed? exit code? (critical unknown 2, first half)
- [x] Stop while quiet: exit code + output when `:8188` has no server
- [x] Plain `comfy stop` (no `--port`) against the untracked instance — refusal shape
- [x] `--dry-run` — report without stopping
- [x] Identity-proof: scratch non-ComfyUI server on `:8188` → refused (not killed)
- [x] Restart = stop + start, verified as a sequence

## Critical unknowns (from the brief)

- [x] 1. Can ComfyUI report **which checkpoint** it currently holds?
- [x] 2. `comfy stop --port 8188` coverage (manual launch) + quiet-port behaviour
- [x] 3. Cost of polling `/system_stats` and `/queue` while a panel is open

## Close-out

- [x] Every endpoint above called, transcript captured, verdict written
- [x] `research/comfyui-api.md` written: per-area transcripts, verdicts, the three
      unknowns answered, exclusions/rejections, deviations
- [x] `research/README.md` verified/unverified tables updated
- [x] ComfyUI stopped, scratch server and logs cleaned, ports free, GPU idle
- [x] No new tests added (research task; transcripts live in the research file)
- [x] "What a panel cannot show" section written for the ComfyUI side
