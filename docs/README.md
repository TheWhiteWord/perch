# docs

Documentation of what exists and how it works. Facts only — anything unresolved
lives in its own file under `open/`.

| File | What it is |
|---|---|
| `design-intent.md` | What perch is, what it refuses to be, its success criteria |
| `app.md` | The app's documentation: architecture, contract, run/install, verified behavior |
| `inference-plane.md` | The machine's inference environment: llama-swap, CUDA, llama.cpp, audio.cpp, ComfyUI, Hermes, the retired Toolbox |
| `llama-swap-api.md` | llama-swap v279 API — live-verified reference and transcripts |
| `comfyui-api.md` | ComfyUI 0.34.2 API + lifecycle mechanism — live-verified |
| `stack-and-deps.md` | The chosen UI stack (Python/GTK4/libadwaita/SNI) and its verified cost |
| `open/` | Unresolved items, one file each, by category (see `open/README.md`) |
| `audio.cpp/` | Upstream per-model docs for the audio.cpp models (setup-time reading) |

The UI specialist's task file is `specs/ui-specialist-task.md` (scope, contract,
deliverables); their distilled inventory is `research/capabilities.md`. Engineering
rules that govern all code: `specs/directives.md`.
