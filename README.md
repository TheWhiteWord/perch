# perch

A top-bar panel for seeing and controlling local AI inference.

**llama-swap** owns every model server (LLM, TTS, ASR). perch reads llama-swap's APIs
and shows you the state; it starts and stops things from one place. ComfyUI is outside
swap by design — driven by the agent session (comfy-mcp lifecycle tools), by hand
(the `comfyui` command, full-page UI), or from perch's own start / stop / restart
buttons (start spawns the same `comfyui` launcher; stop via comfy-cli `--port`;
phase 1 verifies). perch is not an inference server, not a workflow engine, and not
a tool provider for the agent.

- **[docs/design-intent.md](docs/design-intent.md)** — what this is, what it refuses to be
- **[specs/phase-0-stack.md](specs/phase-0-stack.md)** — the inference plane, before any app code
- **[tasks/phase-0.md](tasks/phase-0.md)** — making llama-swap own everything
- **[tasks/phase-1-research.md](tasks/phase-1-research.md)** — what the APIs actually expose
- **[research/README.md](research/README.md)** — verified facts vs open questions

## Status

Phase 0 defined, not executed. No code yet, deliberately: a panel over a half-owned
inference plane is the mistake this repo exists to avoid.

## Related

- `/mnt/AI/Projects/Toolbox_API` — the previous attempt. Kept untouched as reference.
- `/mnt/AI/AI_Runtimes/llama-swap` — the inference plane.
  **Careful:** the binary is v279 but the source checkout in that folder is still v197. Doc
  lookups must use v279 docs (GitHub tag `v279` or the release tarball), never the local
  `README.md`/`config.example.yaml`/`config-schema.json`.
- `/home/davide/.hermes/plugins/toolbox` — the agent's tools. Stays registered; the Toolbox
  **API server** is what phase 0 retires. Plugin is the integration reference.
