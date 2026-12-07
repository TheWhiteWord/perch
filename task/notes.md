# Task notes — critical findings, deviations, handoff facts

Per-task entries for whatever later tasks need to know. Keep entries short
and place them under the task(s) they affect.

## T02 — tray icon (done; notes for what follows)

- Close-to-tray implemented: `window.connect("close-request")` → hide +
  return True; `app.hold()` keeps the app alive; `TrayItem` in `tray.py`
  (bus name `org.kde.StatusNotifierItem-perch`). Activate and
  SecondaryActivate both present the panel.
- The tray ring colors derive from the same snapshot rules the panel
  light uses (danger = unreachable, warning = paused/crashed-empty,
  neutral otherwise, dim when stale) — T03/T05 providers only feed
  snapshots; no tray-side logic needed.
- X-level `XGetImage` reads ARGB redirected windows as empty — judge the
  shell rendering on the composited screen, not via XGetImage.

## T03 / T05 — providers

- `provider.Provider` is **push-based**: `start(on_snapshot)` /
  `stop()`; the callback must fire on the GTK main thread — background
  threads marshal via `GLib.idle_add` (plan → Practices, threading).
- **T05 done (live, 2026-12-07).** Both sections are live; the mocked
  comfy snapshot is gone. The hub paints only after *both* section
  providers have answered once — neither section's startup silence may
  render as its failure state (no unreachable flash). The card gauge
  is the freshest of the two readings by `read_at`; the comfy reading
  is stamped `now` (per-request, never stale while running), the swap
  reading is back-dated by its sample age. `window.notify::visible`
  → `hub.set_panel_visible()` is the comfy cadence signal (1 s open,
  5 s tray-only).
- **`CardReading.read_at` semantics tightened (swap provider)**: the
  no-sample fallback ("monitor never sampled") now keeps the *last
  measured* read_at (0.0 when never) instead of stamping now — before
  the fix, the blind fallback beat the live comfy reading every 5 s
  poll and the card oscillated dim/undim. A stale-flagged blind
  fallback must lose the freshest pick against any live source.
- **Live-but-broken line**: `section_comfy` renders
  `ComfySnapshot.last_error` as an in-section amber banner (light warn)
  — HTTP error from a running server ≠ refused (plain stopped). The
  T07 failure pass should eyeball it with a fake `:8188` holder.
- **Comfy fixtures** (`tests/unit/fixtures/comfy-*.json`, live
  2026-12-07): system_stats idle + SDXL-loaded, queue idle / running /
  pending, jobs idle / in_progress / 7-completed (newest-first — the
  parser relies on create_time, not order), job detail with the
  workflow the checkpoint name parses from. Probe:
  `tests/inference/test-t05-provider-live.py` (headless hub run with
  scheduled stop/start transitions).
- **Render survey facts**: 1-step 64×64 render with the checkpoint
  already resident completes in ~2–3 s (checkpoint load dominates) —
  a mid-job cancel test needs a longer render. `last_job` survives a
  stop and drops when a restarted server's job list comes back empty
  (honest, no residency tracking).
- **The wiring seam is one constructor argument**: `main()` builds
  `PerchApp(provider)`; `_on_snapshot` fans the snapshot out to the
  panel, the tray, and the window's shrink-to-content — the live hub
  replaces the mock there and nowhere else.
- **T03 done (live).** The hub is the default provider
  (`PERCH_PROVIDER=mock` restores the full mock). The swap section is
  live; the comfy section is a *static mocked snapshot* (user decision)
  until T05 — `provider_hub.py::_COMFY_MOCKED` is the single place to
  replace. The live swap provider pushes `SwapReading` (SwapSnapshot +
  CardReading) at the hub; the hub owns the card slot until T05's
  freshest-of-two pick — T05's comfy provider should emit its own
  `CardReading` and the hub then picks by `read_at`.
- **Frozen-sample staleness (verified live)**: after the last model
  unloads, the nvidia-smi monitor pauses but `/api/performance` KEEPS
  the old GPU samples (`t` stops advancing). The stale signal is sample
  age (>12 s), not series absence; a reading's `read_at` is back-dated
  by its sample age, so frozen samples lose the T05 freshest pick
  honestly.
- **No SSE keepalive**: an idle stream is silent and reconnects every
  ~30 s. Reachability is arbitrated by the REST sweep only — never
  render a dropped stream as unreachable (banner flash). A pause
  initiated during a silent/reconnect window shows its banner up to
  ~35 s late; with the stream connected it is immediate.
- **Kind mapping**: the swap config's per-model `metadata.kind` is the
  authoritative signal — arbitrary metadata keys pass through to
  `/v1/models` `meta.llamaswap` verbatim (v279 `model_config.go`,
  source-verified), applied live via SIGHUP hot reload. **All seven
  entries now carry an explicit `kind`** (added 2026-12-07; the panel
  classifies the whole inventory from the config, heuristics are pure
  fallback). Note: a custom `metadata.type` is overwritten by swap's
  internal `type: "model"` — use `kind`.
- **Test naming**: hyphenated `test-*.py` files are *silently skipped*
  by `unittest discover` (verified) — `tests/unit/` uses underscores;
  fixture payloads live in `tests/unit/fixtures/` (live captures
  2026-12-07 + doc-transcript rows).
- `ui/card_room.py` now guards `total_gib == 0` (live providers emit
  0/0 before the capacity is known); the tray already did.
- `SwapSnapshot.version` renders in the swap logs footer — T03 fills it
  from `GET /api/version` (mock shows "v279"). `ComfySnapshot.version`
  renders in the comfy logs footer — T05 fills it from `/system_stats` →
  `comfyui_version` (None when stopped; mock shows "0.34.2").
- `CardReading.read_at` is `time.monotonic()` seconds — the freshest-of-two
  pick compares readings by it. The hub (not the UI) merges.
- Swap rendering rules the UI applies (from the design, in
  `ui/panel.py` / `ui/section_swap.py`): `reachable=False` → red banner,
  power toggle shows Start, every other swap control dimmed; `paused` →
  amber banner + Resume button (paused=True implies reachable);
  `last_error` renders as the amber crash line **only when no model is
  loaded** (empty is never all-good).
- `ComfySnapshot.last_error` exists for the live-but-broken case (HTTP
  error from a running server ≠ stopped). ComfyUI refused connection →
  `running=False`, plain stopped state — not an error.
- The card-room "active work" yellow derives from `job_id` + any model
  `STARTING` — the UI computes it from the normal fields; providers do
  nothing extra.
- Panel open/closed (for the decided comfy cadence 1 s / 5 s) = the
  window's visibility — close hides it (`close-request` → hide), so
  `window.get_visible()` is the signal.
- Mock truth table: `perch/provider_mock.py` (VRAM numbers stand in for the
  two live sources; `crash` state exercises both-blind → stale; the
  dev-only `comfy-starting` state exercises the pending window).

## T04 / T06 — executors

- **T06 done (live, 2026-12-07, user click-through confirmed).** All
  five comfy intents + `OpenComfyLog()` execute through the standard
  dispatch. New contract pieces (user-decided this task):
  `ComfySnapshot.start_log` + `OpenComfyLog()` intent + the "start log"
  link (an in-section amber failed-start notice since the design change
  below); the stop-envelope feedback flows
  through a hub *note* slot into `last_error` (ComfyUI has no error
  endpoint to poll), binds to the post-action running state and clears
  on the next flip; the note outranks the poll-derived error.
- **Zombie-child pitfall (critical for anything perch spawns)**: a
  Popen'd `start_new_session` child that dies stays a zombie under
  perch until reaped — comfy-cli's stop verification then reports
  `stop_failed` for a stop that worked (live: port closed, GPU
  released, envelope a lie). Fix in place for comfy: a daemon
  `Popen.wait()` reaper thread in `executors/comfy.py`. **T07 applied
  the same reaper to `SwapStart`** — verified live: an externally
  killed, perch-spawned swap daemon leaves no zombie.
- **Cancel (live, was source-only)**: `POST /api/jobs/{id}/cancel` →
  `200 {"cancelled": true}`; the job's terminal status is `cancelled`
  (a third status value — `in_progress`/`completed` were the only ones
  seen before); the requested checkpoint stays resident. Recorded in
  `docs/comfyui-api.md` → Cancel + free.
- **Free (live)**: `POST /free` → 200, empty body; release measured
  7.10 → 0.75 GiB in ~1 s with SDXL resident. The oom-guard open item's
  latency question is closed; the coordination question is not.
- **Start log**: `~/.local/state/perch/comfyui.log`, appended per start
  (~163 lines each) — the failed-start bind error lands mid-file (the
  tail is the latest attempt). The mock's dev-only
  `PERCH_MOCK_STATE=comfy-start-failed` exercises the failed-start
  notice and its link.
- Probe: `tests/inference/test-t06-executor-live.py` (full matrix,
  ~3 min, restores the machine to found state).
- **From the T05 pass (live, 2026-12-07)**, still current:
  - `comfy stop --port 8188` works from a **stripped env** —
    `VIRTUAL_ENV=/home/davide/.local/share/comfy-mcp` +
    `PATH=/usr/bin:/bin:/usr/local/bin` only, nothing else needed.
    Envelope on stdout, human line on stderr, both as documented.
  - The setsid-detached spawn survives agent shells; **so does the
    panel app** — launch it detached or the sandbox reaps it when the
    bash call ends (a plain `&` launch vanished mid-acceptance in T05).
  - ComfyUI cold start ~12 s, warm ~8.7 s; the port and the first
    `/system_stats` 200 land together (reconfirmed).
- Intents arrive at `PerchApp._on_intent(intent, enabled)`. The UI already
  filters wrong-state clicks: they arrive with `enabled=False` and are
  only logged. Executors must receive **only enabled=True** intents.
- **Power-toggle pairs**: the single button emits `SwapStart()` only when
  swap is unreachable and `SwapStop()` only when reachable (comfy:
  `ComfyStart()` when stopped, `ComfyStop()` when running) — the UI
  guarantees the pairing; executors just implement both intents.
- The **logs links** in both footers emit `OpenSwapUi()` /
  `OpenComfyUi()` — T04 opens `http://127.0.0.1:8080/ui` for the former,
  T06 opens `http://127.0.0.1:8188` for the latter (xdg-open or
  equivalent; capabilities → Link out).
- **The comfy logs disclosure is the home for the captured start log**
  (user-confirmed split): when T06 spawns ComfyUI with a captured log,
  a failed panel-initiated start should surface there (e.g. a row that
  opens the captured file). "More" stays job info only.
  *(Superseded 2026-12-07, user decision — the logs disclosures are
  gone entirely; see the design-change entry in the T07 block.)*
- Pending windows ("starting…") are provider/hub-side knowledge: set
  `state.Pending.STARTING` on the section snapshot and clear it when the
  service answers; the UI renders it and never invents it.
- Intent logging format: `intent: Preload('embedding')` (see
  `intents.py::_Intent.__str__`).
- **T04 done (live).** The dispatch chain is
  `app.py::_executor_for(intent)` → worker thread → `executors/swap.py`
  function; only enabled intents reach it. T06 plugs the comfy
  executors into the same chain — comfy pending will need a
  `set_comfy_pending` on the hub mirroring `set_swap_pending`
  (`Pending` lives in the section snapshot either way).
- **Pending start window (verified live)**: `SwapStart()` sets
  provider-side `Pending.STARTING` at click, clears it on the first
  `/health` answer (~1 s here); a `/health` answer at click time skips
  the spawn entirely (swap came back on its own). Timeout is 30 s, then
  the reachable/unreachable state is the honest verdict.
- **SwapStop safety (verified live with a fake listener)**: pid from
  `ss -ltnp`, cmdline verified before SIGTERM — a non-llama-swap
  process on `:8080` is refused with a log line and left alive. The
  refusal path is the guarantee that the `bella` swap on `:8000` can
  never be touched (it was not running during the T04 pass; :8000 was
  confirmed untouched).
- `OpenSwapUi()` opens the session browser via `xdg-open` — verified
  live (a tab is the designed behavior).
- **T03 facts T04 builds on (live-verified 2026-12-07):**
  - The `:8080` daemon currently running was spawned during T03
    verification with the exact `SwapStart()` spawn
    (`cd /mnt/AI/AI_Runtimes/llama-swap && setsid ./llama-swap -config
    config.yaml >> llama-swap.log 2>&1 < /dev/null &`) — SIGTERM of the
    old instance went unreachable in ≤5 s, the restart reconnected
    with rows + version back in ~5 s.
  - `GET /props?model=<id>` reconfirmed live: 404 child body, model
    loads anyway (ignore the body, as planned).
  - Failed actions surface on their own: the provider polls
    `/api/metrics/activity` every 5 s and picks the latest ≥500
    error row into `last_error` — executors need not report errors
    themselves, the snapshot does it.
  - Pending ("starting…") is provider-side knowledge per the plan:
    `SwapProvider.set_pending()` + hub `set_swap_pending()` exist and
    are wired to the executor's `SwapStart()` (see the T04 block
    below).

## T07 / T08 — integration pass, packaging

- **T07 done (live, 2026-12-07, user click-through).** Full matrix
  verified against both services; four small fixes landed in-task:
  - **Panel placement is a retry loop, not one move** (~100 ms × ~1.5 s
    after every present): on re-present after a hide GTK4 creates a
    fresh X window and mutter applies its own placement (wrong monitor,
    cascade) which can land *after* a one-shot XMoveWindow — the first
    open after a hide reliably lost the race. Relevant to T08's
    in-session tray/panel check.
  - **Tray re-emission quantized** (arc 1% steps, tooltip 0.5 GiB
    steps): GPU readings jitter below that constantly and every
    signature change re-emits NewIcon/NewToolTip — the host reloads the
    pixmap and the tray hover/tooltip flickered even when idle.
  - **Model chips update in place** (rebuild only when the model set
    changes): per-snapshot rebuilds replaced the widget under the
    pointer — hover highlight and name tooltip flickered. Pattern for
    any future UI list: never rebuild per-snapshot where hover matters.
  - **Banners ellipsize at panel width** (full text on hover): a long
    last_error grew the window past the screen.
- **Crashed-cell technique (for any future failure-mode work)**: the
  activity error surface is *request-scoped* — SIGKILLing a model child
  mid-load produces no activity row and no crash line (the chip honestly
  returns to idle). A real start failure needs a request: a scratch
  config entry (broken model path) + SIGHUP hot reload + one request →
  500 "upstream command exited prematurely" → crash line. **The scratch
  entry must be in a group** — models outside every group are unroutable
  (404 "no router for requested model"). Revert config + SIGHUP after;
  the crash line lingers until a newer activity error or a daemon
  restart (activity is in-memory — the swap restart clears it).
- **Not covered, with cause**: network-path unbind needs root (no
    passwordless sudo on this box) — equivalent blindness is covered by
    the external kills and both-down states; Wayland placement is
    guarded in code but unchecked (this session is X11); tray degrade
    stays code-parity-verified (user chose to skip killing the session
    watcher).
- **Panel-initiated comfy stops verified clean**: comfy-cli verifies a
  perch-spawned (setsid) ComfyUI process fine — the stop-note surface
  (port_not_listening/unverified_process) did not trigger live and
  renders through the same amber line as the live-but-broken case
  (which was eyeballed with a fake 500 holder on :8188).
- The user stopped ComfyUI twice mid-pass (no app deaths — panel
  start/stop round-trips all clean); "closing the panel changes
  nothing" held throughout — perch survived every service kill without
  a restart.
- **Design change (user decision, 2026-12-07)**: the logs disclosures
  are removed from both sections — their only always-present unique
  content was the version, and their "logs" link duplicated the
  open-UI buttons. The version is now a dim line inside each section's
  expander (Models / More); the comfy failed-start surface is an
  in-section amber notice with a "start log" link (same pattern as the
  live-but-broken line); the swap crash banner keeps its own logs
  link. `specs/ui-design.md` and `docs/app.md` match.
- **From the T05/T06 passes for the failure-mode matrix**: the comfy
  live-but-broken amber line has never been eyeballed with live data
  (fake `:8188` holder renders it); the stop-note surface
  (`port_not_listening`/`unverified_process`) renders in the same
  line; the dev-only mock cell `comfy-start-failed` exercises the
  "start log" link without breaking anything; and the swap
  zombie-reaper decision (T06 block above) can be folded in here.
- **Commissioned icon set**: `specs/icon-spec.md` inventories every icon
  with new `perch-*-symbolic` keys. When the UI specialist delivers,
  plug-in = files into `perch/icons/` + one commit rewiring the lookup
  constants (stock same-name overrides do NOT work — the theme wins,
  verified). T08's `.desktop` also needs the full-color app icon from
  that spec (hicolor install).
- **No quit surface exists in the design**: closing the panel hides to
  tray; SIGTERM is the only stop path. If a user-facing quit is wanted,
  it is a design addition to decide before the T07 pass (see the T02
  Final Brief).
- The tray degrades but the degrade path (watcher absent) was verified by
  code parity with `tests/desktop/test-tray-icon-render.py`, not live this
  session — the T07 failure pass can cover it if it wants the watcher
  gone for a moment.
- **Window positioning is X11-only**: GNOME's WM ignores
  `_NET_MOVERESIZE_WINDOW` (tested live) but honors an `XMoveWindow`
  configure request on the client — that is how `app.py` places the panel
  top-right. On Wayland the compositor positions (guarded in code); a
  Wayland session check should cover placement during the T07 pass.
- The panel has **two independent disclosures** (Models, More — the logs
  disclosures were removed, see the design-change entry above) — the
  render-matrix pass should eyeball each with live data, and the window
  height tracks them (shrink-to-content follows the reveal animations).
- "Closing the panel changes nothing about what is running" (Stage-4
  acceptance) now means hide-to-tray: the app and both provider
  connections stay up with the window hidden.

## All tasks — environment

- **`python3-gi-cairo` is required** for any cairo-based custom drawing
  (PyGObject's cairo bridge). Installed 3.48.2-1, user-approved, recorded in
  `docs/stack-and-deps.md`. Without it, `DrawingArea` draw funcs raise
  "Couldn't find foreign struct converter for 'cairo.Context'".
- Launch perch in agent-sandboxed shells with
  `env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch` (bundled libstdc++
  breaks typelib loading); the user's own session is unaffected. Confirmed
  live in T01 on display :1.
