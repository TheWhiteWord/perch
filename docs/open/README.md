# Open items

One file per unresolved question, verification, or decision — the facts live in
the docs; only what is *not yet settled* lives here. Every file states the
question, why it matters, and how to settle it. When an item is settled, fold the
outcome into the relevant doc (`docs/`, `research/capabilities.md`) and delete
the file.

## Categories

- **`desktop/`** — the desktop sessions (GNOME/COSMIC, tray, autostart)
- **`inference/`** — the inference plane (llama-swap, llama.cpp, Hermes, OOM)
- **`ui/`** — the panel's information surfaces

## Index

| File | One line |
|---|---|
| `desktop/tray-cosmic.md` | COSMIC session: does the tray icon render, and which click activates? |
| `desktop/tray-gnome-wayland.md` | GNOME Wayland: one render check pending |
| `desktop/autostart-cosmic.md` | Does `cosmic-session` honor XDG autostart? |
| `inference/swap-config-dead-keys.md` | Production config carries dead listen keys (v279) |
| `inference/oom-guard.md` | Decided generation-script VRAM guard — unimplemented, one measurement pending |
| `inference/hermes-effort-400.md` | Hermes effort selector can produce 400s on Qwen — narrow or accept? |
| `inference/pause-config-reload.md` | Does swap's paused state survive a config reload? |
| `ui/comfy-job-progress.md` | Running comfy jobs show no progress — dots only; want percentage/elapsed? |

## Not tracked (revisit only if circumstances change)

- `PUT /api/profiles/active` — unexercised because no profiles exist in this
  config. Test it only if profiles are ever adopted.
