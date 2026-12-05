# perch — state of knowledge

What has been **verified by execution** on this machine, and what has not. Anything in the
second table may not be used as a design assumption.

## Verified

| Fact | Evidence |
|---|---|
| Installed llama-swap is **v197** (`cc77139f`, 2026-03-02) | `llama-swap --version` |
| v197 has **no** `/comfyui` route and no `/api/performance` | `grep -rn comfyui --include=*.go` → 0 hits |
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
| `/api/performance` semantics, retention, `?after=` | Panel refresh design | Call it on v279 |
| Does `/api/performance` see VRAM inside child processes (ComfyUI checkpoints)? | Whether panel can show real usage | Load a checkpoint, compare |
| Does swap route `/v1/audio/speech` to a model, or only chat? | Whether audio can live under swap at all | Test on v279 |
| Can swap load a model without a request to it? | "Preload" button feasibility | Test |
| What `/running` shows for an up-but-idle `cmd` process | ComfyUI idle row in panel | Test |
| Top-bar icon reachable on GNOME 46/X11 | Whole product premise | Install extension, render one |
| `/free` release latency when idle | Eviction timing | Call it, measure |
| Can ComfyUI report *which* checkpoint it holds? | Panel showing names vs just memory | Test |

## Superseded

The old `docs/stack-redesign.md` in `Toolbox_API` (D1–D19) remains as reference. Its
conclusions about *mechanism* are still the evidence base; its conclusions about *product
shape* (Toolbox-as-supervisor) are superseded by perch's separation of concerns.
