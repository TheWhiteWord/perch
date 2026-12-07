# perch — state of knowledge

What has been **verified by execution** on this machine, and what has not. Anything in the
second table may not be used as a design assumption.

## Verified

| Fact | Evidence |
|---|---|
| Installed llama-swap is **v279** (`8c8589e`, 2026-12-04) | `llama-swap --version` |
| v197 had no `/comfyui` route and no `/api/performance` (historical; binary replaced) | `grep -rn comfyui --include=*.go` → 0 hits |
| Full v279 route table, incl. `/api/inflight/{id}/cancel`, `/api/captures/{id}`, `/api/mcp`, `GET /props` | live `/api/mcp` → `code__read` (`internal/server/server.go`) |
| `/running` record: `{model,state,cmd(proxy-resolved),proxy,ttl,name,description}`; states `starting`/`ready` | live survey, `research/llama-swap-api.md` |
| `/v1/models` includes per-model `status.value` (`unloaded`/`loaded`) + config metadata | live survey |
| `/api/performance`: devices incl. GPU (`pci:…`), 5 s cadence, ~1 h retention, `?after=` cursor; **GPU monitor is device-wide nvidia-smi** (sees all processes' VRAM) but **pauses while no model is loaded** | live survey + v279 schema via `/api/mcp` |
| swap CAN load a model without an inference request: `GET /props?model=<id>` (`&autoload=false` → explicit 409, no start) | live survey |
| swap routes non-chat paths (`/v1/audio/speech` live re-verified; `/v1/audio/transcriptions` phase-0 Task 2) | live survey, `tests/inference/audio/` |
| Pause = unload-all + reject new requests (503 `"all inference is paused"`); in-flight streams get a 503 `"server is shutting down"` frame then close; resume is lazy reload | live survey |
| Unload (all and per-id) also kills persistent-group members (`embedding` NOT spared); per-id is non-blocking (~50 ms) | live survey |
| `POST /api/inflight/{id}/cancel` → 200; stream closes with no error frame (client sees truncation) | live survey |
| SSE `/api/events` types: `modelStatus` (state, readySince, uptimeMs), `inflight`, `logData`, `activity`, `uiConfig`, `profileChanged`, `pauseChanged`; data field is a JSON string (double parse) | live survey + v279 source |
| Failure surface: failed `cmd` → 500 to trigger (`src:llama-swap`), WARN in `/logs`, `error_msg` in `/api/metrics/activity`; `/running`/`/v1/models` show nothing | live survey (scratch instance) |
| All swap-side errors carry `{"src":"llama-swap","error":{…}}` — distinguishable from upstream errors | live survey |
| v279 config has **no `server.listen` key** — listen is a `-listen` flag; production config's `server:` block is dead (coincides with default `:8080` today) | live survey (scratch config bound `:8080`) |
| Idle ComfyUI 0.34.2 loads **no checkpoint** | `/system_stats`: `torch_vram_free` 0.02 GiB, `vram_free` 14.66/15.56 GiB; `nvidia-smi` delta ~260 MiB; RSS ~1.5 GB |
| ComfyUI `POST /free` sets a flag read by the worker's **idle** branch | `main.py:421-424` at 8-space indent, outside the `queue_item is not None` body |
| ComfyUI `/free` needs `free_memory` or `unload_models` true | `server.py:1192-1200` |
| ComfyUI exposes job lifecycle | `GET /api/jobs`, `/api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, `GET /queue` |
| ComfyUI exposes `torch_vram_free`, distinguishing its own pool from total | `server.py:707-717` |
| Swap `routing.router.use` = `group` \| `matrix` \| `capacity`, default `group` | v279 `config.example.yaml` |
| `capacity` router models declared pools, not measured memory | same, `pools` + `capacities` are operator-declared integers |
| Swap loads on request; no preload endpoint besides `hooks.on_startup.preload` | config example |
| GNOME 46 / X11, **no** tray extension installed | `gnome-shell-extension-appindicator` `Installed: (none)`, extension dirs empty |
| Hermes plugin is in-process Python, not MCP | `~/.hermes/plugins/toolbox/__init__.py` `register(ctx)` |
| Toolbox `COMFYUI_URL` defaults to `:8188`, bypassing swap | `app/config.py:35` |
| comfy-mcp takes `COMFYUI_URL`/`_HOST`/`_PORT`, also defaults to `:8188` | `comfy_mcp/target.py:32` |
| ComfyUI **cannot report which checkpoint it holds**: no state endpoint names a resident model (SDXL loaded, all introspection endpoints grepped); the name lives only inside job records' workflows (`/api/jobs`, `/history`) as "requested" | live survey, `research/comfyui-api.md` |
| `vram_free` (device-wide, always fresh) is the honest ComfyUI memory number; `torch_vram_free` is a red herring under cudaMallocAsync (13.6 MB free even with SDXL resident) | live survey |
| `comfy stop --port 8188` stops a manually-launched, CLI-untracked ComfyUI (envelope `stopped:true, untracked:true`, exit 0); quiet port → `port_not_listening` exit 1; non-ComfyUI port holder refused (`unverified_process`) and left alive | live survey, comfy-cli 1.16.0 |
| ComfyUI start (detached launcher spawn): ready in 8.7–12.1 s; TCP port open and first `/system_stats` 200 land within ~8 ms; process survives the spawning shell; log capture works; SIGTERM stop leaves no log trace | live survey |
| ComfyUI `/ws`: a passive observer receives only `status` broadcasts (queue depth); `progress_state`/previews are addressed to the submitting client's socket (`comfy_execution/progress.py`) | live survey + installed 0.34.2 source |
| ComfyUI polling cost: `/system_stats` 1103 B @ 1.4 ms, `/queue` 42 B @ 0.3 ms, `/api/jobs` @ 0.3 ms — 1 s polling of all three is negligible | live survey |
| ComfyUI has no `/health` route; liveness = port check or `/system_stats`; unknown paths return bare 404 (no JSON error body) | installed 0.34.2 source + live survey |
| System Python 3.12 **has** PyGObject 3.48.2 (Gtk 4.14, Adw 1.5 typelibs importable) — the earlier "no GTK bindings" row was a venv-scoped check | import checks, T3 survey |
| GNOME tray host: `gnome-shell-extension-appindicator` 58 installed (apt) + enabled; shell must restart once to scan the dir; watcher `org.kde.StatusNotifierWatcher` live on bus | live, T3, user-confirmed rendering |
| SNI tray item on GNOME X11: icon renders in top bar; extension requires `Menu` property or drops the item silently (journal error); double-click → `Activate` → Adw window opened; single click dead without a D-Bus menu | live, T3, `tests/desktop/test-tray-icon-render.py`, user-confirmed |
| COSMIC `cosmic-applet-status-area` implements SNI watcher + `com.canonical.dbusmenu` host natively (no extension needed) | strings in installed binary, T3 |
| Pop!_OS 24.04 sessions available: `gnome` (X11), `gnome-wayland`, `cosmic` (Wayland) — "standard Pop!_OS setting" = COSMIC | `ls /usr/share/xsessions /usr/share/wayland-sessions` |

## Unverified — do not assume

| Claim | Why it matters | How to settle |
|---|---|---|
| Pause surviving a config reload / restart (documented, not exercised) | Panel pause-state fidelity | Test with `-watch-config` |
| `PUT /api/profiles/active` (no profiles exist in this config) | Only if profiles are ever adopted | Test then |
| COSMIC Wayland: SNI icon render + click matrix (host is source-verified) | Perch's second desktop — click semantics decide the interaction spec | Run `python3 tests/desktop/test-tray-icon-render.py` in a COSMIC session |
| GNOME Wayland: tray icon render (extension is display-agnostic) | Same code path as X11, one check | Same script in a GNOME Wayland session |
| `cosmic-session` honors `~/.config/autostart` (XDG autostart) | Perch session-autostart on COSMIC | Check inside a COSMIC session |
| Middle-click → `SecondaryActivate` on GNOME | Tray interaction completeness | Falls out of the session re-runs |
| `/free` release latency when idle | Eviction timing | Call it, measure |

## Superseded

The old `docs/stack-redesign.md` in `Toolbox_API` (D1–D19) remains as reference. Its
conclusions about *mechanism* are still the evidence base; its conclusions about *product
shape* (Toolbox-as-supervisor) are superseded by perch's separation of concerns.
