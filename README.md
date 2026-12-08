# perch

A top-bar panel for local AI inference. perch lives in your system tray and
answers, at a glance: what is running on this machine right now, what VRAM is
it using, and can I change that from here? It observes your inference servers
and presses their buttons; it owns no state, no lifecycle logic, and it is
never the only way to do anything.

![perch — panel](assets/screenshots/panel.png)
![perch — model inventory](assets/screenshots/panel-models.png)

*(the tray ring shows total VRAM, the panel shows the rest.)*

## What it shows and does

- **VRAM at a glance** — a ring gauge in the tray plus a card gauge in the
  panel, fed by the GPU directly (nvidia-smi), so unloading a model visibly
  drops the gauge — no stale numbers.
- **llama-swap section** — live model inventory with per-model state chips;
  start, pause/resume, unload, preload, unload-all; every button pulses
  amber while its action is in flight.
- **ComfyUI section** — start/stop/restart, the running job with cancel,
  manual VRAM free, the ComfyUI UI and log one click away.
- **Honest failure surfaces** — typed refusals become button feedback ("no,
  because…"), degraded states (paused, unreachable) become amber banners,
  and a failed start links its captured log.
- **A panel that behaves** — double-click the tray ring to open it, drag it
  anywhere, close it with the X; the app keeps observing from the tray.
  Right-click the tray icon to quit for real.
- **Observer-only at startup** — whatever launches perch (you, the app grid,
  the session autostart), it never starts a server.

What it is not: an inference server, a workflow engine, a model manager, or
a supervisor. It has no opinion about what should be running — it shows what
*is* running and lets you act.

## Requirements

Linux with a GTK4-capable desktop — GNOME on Wayland (the supported
default), GNOME on X11, or COSMIC — and the system Python 3 with
PyGObject:

```
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1.0 gnome-shell-extension-appindicator
```

(the last package is the GNOME tray host; COSMIC has one built in). No pip,
no venv — perch runs on the system Python and needs nothing from PyPI.

Wayland is where perch is verified: window resizes are size-latched (no
flicker when the panel grows or shrinks) and the compositor places the
panel. On X11 everything works, with two platform caveats: every window
resize shows a brief stretch of the previous frame (X11 compositor
physics), and each open claims a fixed top-right spot instead.

On the machine itself you need the things perch observes: **llama-swap**
(default `:8080`) and/or **ComfyUI** (default `:8188`). perch is useful with
either or both.

## Install

From the repo root:

```
make install
```

That gives the current user:

- the `perch` command (`~/.local/bin`)
- the app-grid launcher and icon
- the session autostart entry — at login only the tray ring appears, and
  nothing is started by it
- the config template at `~/.config/perch/perch.toml`, if none exists yet

`make uninstall` removes all of it (the config is kept — it is user data).
The installed copy is a snapshot: run `make install` again after a `git pull`
to update it.

### Configuration

Machines differ — binaries live in different places. Explicit values in
`~/.config/perch/perch.toml` always win; anything unset is auto-discovered
where a convention exists:

```toml
# llama-swap is a compiled binary in an arbitrary directory: no convention
# to discover. Set at least swap_dir — the rest defaults to conventional
# names inside it.
swap_dir = "/home/you/llama-swap"

# ComfyUI: auto-discovered if installed conventionally (~/.local/bin, PATH).
# Set these only for non-conventional locations:
#comfy_launcher = "/home/you/.local/bin/comfyui"
#comfy_cli = "/home/you/.local/share/your-venv/bin/comfy"
```

## Run

From the repo root, system Python:

```
/usr/bin/python3 -m perch
```

Or just launch **perch** from the app grid / tray after `make install`.
Double-click the tray ring to summon the panel, drag it wherever you like,
right-click the tray icon to quit. Where it opens is the session's call:
on Wayland the compositor places the window; on X11 each open starts at
the default spot, top-right.

Closing the panel changes nothing about what is running — the app keeps
observing from the tray.

## How it works

**llama-swap** owns every model server (LLM, TTS, ASR — started on request,
accounted in one place); **ComfyUI** stays outside swap by design, with no
supervisor: whoever needs it starts and stops it — the user, a launcher, or
perch's buttons. perch reads the two HTTP APIs (swap's SSE event stream plus
REST; ComfyUI's jobs API) and renders them; every button maps to one API
call on a worker thread. Details: [`docs/app.md`](docs/app.md).

## Documentation

| Doc | What it gives you |
|---|---|
| [`docs/design-intent.md`](docs/design-intent.md) | What perch is, what it refuses to be |
| [`docs/app.md`](docs/app.md) | The app: architecture, data contract, run/install, verified behavior |
| [`docs/inference-plane.md`](docs/inference-plane.md) | The environment perch runs against (llama-swap, ComfyUI) |
| [`specs/directives.md`](specs/directives.md) | Engineering rules that govern all code in this repo |
| [`docs/open/`](docs/open/README.md) | Unresolved items, one file each |

API references (live-verified): [`docs/llama-swap-api.md`](docs/llama-swap-api.md),
[`docs/comfyui-api.md`](docs/comfyui-api.md),
[`docs/stack-and-deps.md`](docs/stack-and-deps.md).

Everything in the panel and both live failure-mode matrices are
user-verified on a real machine — see `docs/app.md` → Verified behavior.
