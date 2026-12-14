# perch UI design — decided

**Chosen approach:** B (refined final candidate) — approved as the working design.
**Visual source of truth:** `specs/perch_approach_b_final_candidate.html` — an
interactive mockup of all six states; open it in a browser to see the design
live. This doc is the durable spec distilled from it (and from the Phase A
handoff that was cut short), so implementers do not have to parse its JS.
**Task context:** `specs/ui-specialist-task.md` (constraints, contract, phases).

## Structure — three layers, expanding by decision

1. **Tray icon (the primary layer).** A ring gauge: the arc is VRAM used of
   16 GiB; color encodes the machine state (red = swap unreachable, amber =
   paused or crashed-with-nothing-loaded, otherwise neutral); a stale reading
   dims it. State is readable without opening anything.
2. **Popover panel (~320 px, compact — never a big window).** Top: a
   card-room header (ring with "X.X of 16", thin usage bar — grey by
   default, yellow while work is actively running (a render in progress or
   a model loading) or when usage passes 85%; usage alone never draws
   attention, activity does — the arc length carries the level. "card
   reading stale" label when dimmed, grey like the rest of the card-room
   text). Then state banners when present.
   Then two independent sections:
   - **llama-swap:** indicator light; a power toggle — a single button
     slightly larger than the rest, showing Start when the daemon is down
     and Stop when it is running; then pause/resume, unload-all, open swap
     UI; and a collapsed "Models" expander (chips + the version line).
   - **ComfyUI:** indicator light + queue dots; the same power-toggle
     pattern (Start when stopped, Stop when running); then restart, cancel
     current job — shown only while a job runs — free VRAM, open ComfyUI;
     and a collapsed "More" expander (render progress while a job
     runs, the render records list, the version line). The section
     carries an in-section amber notice for the two server states that
     need explaining: a live-but-broken server (HTTP answer from
     something that is not a healthy ComfyUI) and a failed
     panel-initiated start (the notice's link opens the captured start
     log). Render outcomes live in the records list, not the section
     body.
3. **Detail layers (expand = a decision).**
   - Models: per-model icon chips — loaded = green fill, starting = amber
     pulsing, idle = neutral, all dimmed when swap is down; click a chip =
     preload or unload intent. The swap version renders as a dim line under
     the chips.
   - ComfyUI "More" has two render surfaces.
     Live, while a job runs: the render-progress block — a green job
     bar (sampling work done across the job's samplers) with a thin
     amber step bar under it (the current sampler's steps, e.g. 12/20)
     and a dim "step 12/20 · 3:42" line. The bars appear only while
     the /ws observer actually receives this job's events
     (client_id-less submissions — comfy-mcp/agents; browser-submitted
     jobs keep private progress and degrade to the elapsed line
     alone, never a faked bar); the elapsed line always shows while a
     job runs.
     Terminal, always: the render records list — every render the
     server still remembers (`/api/jobs` terminal rows), newest on
     top, older ones pushed down. Each record is an object composed
     of: the frozen bar (green = completed — full by definition;
     red = failed or cancelled — frozen at the last progress the
     observer saw, honestly empty when none was seen), the last step
     count seen (e.g. "12/20 steps", omitted when unknown), the run
     duration from the row's execution times, the saved output's file
     name and its true pixel size (read from the image file itself
     via the preview cache — the jobs API carries no dimensions),
     the requested checkpoint, and — failures only — the upstream
     exception as a red one-line
     message attached to the record (completed green already says
     success). A per-record X hides that record; a "clear" link hides
     them all — dismissal is view state over server truth, never a
     panel-owned log: a ComfyUI restart empties the list for real.
     Both also delete the record's cached preview copy (the X per
     file, clear for every visible one).
     Five records fit before the list scrolls. No pause state exists
     upstream (0.34.2 has no pause mechanism — verified live and
     source) and none is invented client-side. Then the ComfyUI
     version as a dim line.
   - Version lives in the detail layer, one click away: it is reference
     info, not state. The open-UI buttons are the single link to each
     server's own log surface — a separate "logs" link would duplicate
     them. The crash line's logs link (swap) is the exception: it appears
     only with a crash, as that state's diagnostic path.

## Visual language

- **Indicator lights over words:** on = green filled, idle = hollow,
  warn = amber, err = red, busy = green with a slow pulse. The pulse is the
  only animation.
- **Banners, not dialogs:** red "swap unreachable", amber "inference stopped",
  amber crash line with a logs link (empty is never rendered as all-good).
- **Icons:** symbolic (the mockup uses Tabler; the GTK port uses symbolic
  equivalents — e.g. `emblem-ok`, `media-playback-pause`, or hand-drawn
  symbolic SVGs where nothing fits).
- Colors follow libadwaita tokens (success/warning/danger fills and text);
  dark/light follows the system.
- Disabled actions dim to ~35% and log "(disabled in this state)" instead of
  acting — wrong-state actions are never hidden, only dimmed.

## The six states (the render matrix)

| State | Tray ring | Popover |
|---|---|---|
| Normal | neutral arc, some VRAM | both sections green; loaded chips lit |
| Preloading | neutral arc | starting chip pulses amber |
| Swap down | red arc | red "swap unreachable" banner; every swap action disabled except the power toggle, which shows Start; section dimmed; ComfyUI unaffected |
| Paused | amber arc | amber "inference stopped" banner; resume button offered |
| Model crashed | amber arc | amber error line ("X failed to start") + logs link; chips empty — never "all good" |
| Render running | neutral arc, high | ComfyUI light busy-pulses; queue dots = pending depth; swap section unaffected |

## Intents (exact, from the mockup — these are the contract)

`SwapStart()` · `SwapStop()` · `Preload(id)` · `Unload(id)` · `PauseAll()` ·
`Resume()` · `UnloadAll()` · `OpenSwapUi()` · `ComfyStart()` · `ComfyStop()` ·
`ComfyRestart()` · `OpenComfyUi()` · `OpenComfyLog()` ·
`OpenRenderOutput(filename, subfolder)` · `DropRenderOutput(filenames)` ·
`CancelJob(id)` · `CancelAllJobs()` · `Free()`

Plus two pure-UI toggles (Models / More expansion) that emit nothing.
Each section's **power toggle** is the single UI home of its lifecycle pair —
the same slightly-larger button shows Start when the server is down and Stop
when it is running, emitting the matching intent. `CancelJob` cancels
ComfyUI's current job (id from
`/api/jobs`); its button appears only while a job is running. `CancelAllJobs`
is the batch verb that shares the free-VRAM slot while renders wait behind
the run. `OpenRenderOutput` fetches the record's saved output over `/view`
into perch's preview cache (verified complete before it is cached) and opens
it in the default viewer; `DropRenderOutput` deletes cached previews — the
records list's X and clear emit it as they hide rows. `Free` is the
manual VRAM-release button (`POST /free {unload_models, free_memory}`).
Swap-side in-flight cancellation (`POST /api/inflight/{id}/cancel`) is not in
the design — no surface asks for it.

## Contract mapping — what feeds each element (capabilities rows)

| Element in the design | Data source (`research/capabilities.md`) |
|---|---|
| Swap start/stop buttons | no endpoint — daemon lifecycle: start = detached spawn of the swap binary with the production config (verified stage 0); stop = resolve the `:8080` listener's pid, verify it is `llama-swap`, SIGTERM. Never touches other swap instances (e.g. the `bella` one on `:8000`) |
| Card-room ring/bar (header + tray arc) | freshest of the device-wide readings, the direct nvidia-smi source primary (fresh always, ~5 s poll), swap `/api/performance` GPU mem and ComfyUI's `vram_free` fallback (fresh while their service reports); stale only when every source is blind (user decision 2026-12-07, amending the Stage-0 two-source pick — swap freezes its monitor when idle, so "both services blind" was the normal empty state) |
| Swap section light | `/running` + `/v1/models` states (or SSE `modelStatus`) |
| Swap banner (paused) | SSE `pauseChanged` — REST cannot distinguish paused from idle |
| Swap banner (unreachable) | connection failure, explicit |
| Crash line + logs link | `/api/metrics/activity` `error_msg` / `logData` SSE / `/logs` |
| Model chips (which, loaded/starting) | `/v1/models` inventory + `status.value`; starting state via `/running`/SSE |
| ComfyUI light + queue dots | `:8188` port / `/system_stats`; `/queue` depth |
| ComfyUI render records (More expander) | `/api/jobs` terminal rows, newest first — `status`, `execution_error`, run duration (`execution_start/end_time`); frozen bar + steps from the /ws observer's per-prompt store, checkpoint and saved output from the per-id detail fetch; the output's file name and true dimensions read from the image file itself via the preview cache (`perch/renders.py` — the API carries none); X/clear are view-side dismissal and delete the cached preview |
| ComfyUI render progress (More expander) | `/ws` `progress`/`progress_state` broadcast for client_id-less submissions — job bar = summed sampler steps, step bar = current sampler; elapsed from `/api/jobs` `create_time` |
| Last-job line | `/api/jobs` + `/api/jobs/{id}` workflow — labeled "last used" |
| Cancel button (while a job runs) | current job id from `/api/jobs` → `POST /api/jobs/{id}/cancel` |
| Free-VRAM button | `POST /free {"unload_models": true, "free_memory": true}` |
| ComfyUI start/stop/restart feedback | locally-initiated pending action, then port/state; stop envelope is typed (`port_not_listening`, `unverified_process`) |
| Swap version line (Models expander) | `/api/version` |
| ComfyUI version line (More expander) | `/system_stats` `comfyui_version` |

## Notes for the GTK port

- The mockup's model names are placeholders (qwen-14b, gemma-12b, coder-7b,
  embed, tts, asr, voice). The real inventory is the 7 configured models
  (`docs/inference-plane.md`): 2 Qwen chat, GLM vision, embedding, pocket_tts,
  qwen3_asr, qwen3_tts — chip icons per type (chat, vision, embedding, TTS,
  ASR).
- The mockup is the visual target, not code to port: its CSS/JS is
  browser-only; everything rebuilds in GTK 4 / libadwaita per the stack
  (`docs/stack-and-deps.md`).
- Deeper detail layers (activity table, log view) are deliberately not
  designed yet — the layering leaves room; design them when needed, not in
  Phase B.
- Activation is **double-click on GNOME** (single-click is dead there by
  the host's rule). The item exposes a `Menu` property pointing at a
  minimal hand-rolled `com.canonical.dbusmenu` server with one item —
  "Quit perch" on right-click (user decision 2026-12-07, superseding the
  earlier no-menu-server decision: a quit surface is needed now that the
  launcher can restart the app; the menu exists only for Quit — double
  -click stays the panel activation). On COSMIC the same adapter may get
  direct single-click activation (pending the session check,
  `docs/open/desktop/tray-cosmic.md`).
