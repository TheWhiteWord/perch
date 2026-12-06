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
| No GTK bindings in either Python (`gi`, `pystray` absent) | import checks |
| Hermes plugin is in-process Python, not MCP | `~/.hermes/plugins/toolbox/__init__.py` `register(ctx)` |
| Toolbox `COMFYUI_URL` defaults to `:8188`, bypassing swap | `app/config.py:35` |
| comfy-mcp takes `COMFYUI_URL`/`_HOST`/`_PORT`, also defaults to `:8188` | `comfy_mcp/target.py:32` |

## Unverified — do not assume

| Claim | Why it matters | How to settle |
|---|---|---|
| Pause surviving a config reload / restart (documented, not exercised) | Panel pause-state fidelity | Test with `-watch-config` |
| `PUT /api/profiles/active` (no profiles exist in this config) | Only if profiles are ever adopted | Test then |
| Top-bar icon reachable on GNOME 46/X11 | Whole product premise | Install extension, render one |
| `/free` release latency when idle | Eviction timing | Call it, measure |
| Can ComfyUI report *which* checkpoint it holds? | Panel showing names vs just memory | Test |

## Superseded

The old `docs/stack-redesign.md` in `Toolbox_API` (D1–D19) remains as reference. Its
conclusions about *mechanism* are still the evidence base; its conclusions about *product
shape* (Toolbox-as-supervisor) are superseded by perch's separation of concerns.
