# perch

A top-bar panel for seeing and controlling local AI inference — what is running
on this machine right now, what is it using, and can I change that from here?
It observes and presses buttons; it owns no state, no lifecycle logic, and it is
never the only way to do anything. It is not an inference server, not a workflow
engine, and not a tool provider for the agent.

## Status

The app exists and is verified: the full panel, the tray ring, and both
live backends (llama-swap, ComfyUI) run against the real machine — every
render-matrix cell and failure mode is user-confirmed (see
`docs/app.md` → Verified behavior). Run it from the repo root:

```
/usr/bin/python3 -m perch
```

or install it for any user with one command — `make install` gives the
`perch` command, the app-grid launcher, the session autostart observer,
and the grid icon; `make uninstall` removes it all. Prerequisites and
details: `docs/app.md` → Run. perch is observer-only at startup:
whatever launches it, it never starts a server.

## Read this first

| Doc | What it gives you |
|---|---|
| [`docs/design-intent.md`](docs/design-intent.md) | What perch is, what it refuses to be |
| [`docs/app.md`](docs/app.md) | The app's documentation: architecture, contract, run/install, verified behavior |
| [`specs/directives.md`](specs/directives.md) | Engineering rules — non-negotiable, governs all code |
| [`research/capabilities.md`](research/capabilities.md) | The UI inventory: everything the panel can show and do |
| [`specs/ui-specialist-task.md`](specs/ui-specialist-task.md) | The task file for the UI specialist — scope, contract, deliverables |
| [`specs/ui-design.md`](specs/ui-design.md) | The decided UI design (approach B; interactive mockup alongside) |
| [`docs/inference-plane.md`](docs/inference-plane.md) | The environment perch runs against (llama-swap, ComfyUI, Hermes) |
| [`docs/open/`](docs/open/README.md) | Unresolved items, one file each, by category |

Reference (live-verified): [`docs/llama-swap-api.md`](docs/llama-swap-api.md),
[`docs/comfyui-api.md`](docs/comfyui-api.md),
[`docs/stack-and-deps.md`](docs/stack-and-deps.md). Test probes: `tests/`
(see its README — live verification only, no automated suite).

## The plane in one paragraph

**llama-swap** (v279, `:8080`) owns every model server — LLM, TTS, ASR —
started on request, accounted in one place. **ComfyUI** (`:8188`) stays outside
swap by design, with no supervisor: whoever needs it starts and stops it (the
agent session, the user's launcher, or perch's buttons). **Hermes** talks to swap
directly for chat, TTS and STT. perch reads the two HTTP APIs and renders them.
Details: `docs/inference-plane.md`.

## Related

- `/mnt/AI/AI_Runtimes/llama-swap` — the inference plane. **Careful:** the
  binary is v279 but the source checkout in that folder is still v197; doc
  lookups must use v279 material (GitHub tag `v279` or the release tarball).
- `/mnt/AI/Projects/Toolbox_API` — the previous attempt, untouched as reference.
  Its API server is retired from the inference path.
