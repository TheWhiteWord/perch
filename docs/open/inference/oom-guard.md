# OOM guard — decided, unimplemented, one measurement pending

**Category:** inference · **Status:** design decided (2026-12-06, user); not yet
implemented in the generation scripts; one verification outstanding

## The decided design (verbatim from the decision)

The guard lives in the generation scripts, not in the agent and not in perch.
`run_workflow.py` / `run_batch.py`, guarded once in shared `_common.py`:

- **Before submitting:** `GET swap :8080/running`; if models are loaded, unload
  per id, poll ≤ 30 s, then proceed **regardless** (fail-open). Local-host
  targets only; `--keep-llm` opts out.
- **After, in a `finally`:** `POST :8188/free {"unload_models": true,
  "free_memory": true}`.
- The swap **daemon** is never touched: models reload on the next request
  (native request-triggered load) — a local agent's brain pays one cold reload
  per render task.
- perch additionally gets a manual `/free` button (same decision).
- Known ceilings, accepted: the comfy-mcp `run_workflow` tool bypasses the guard
  (DynamicVRAM slow-lane is the fallback); a render overlapping in-flight
  generation may break that one stream — it recovers on retry.

## Verified pieces the guard relies on

- Unload semantics: `POST /api/models/unload` (all) and `/api/models/unload/{id}`
  — per-id is non-blocking (~50 ms); unload-all does **not** spare the
  persistent `embedding` model (it reloads in ~1 s; acceptable).
  (`docs/llama-swap-api.md` §Control semantics)
- ComfyUI `/free` requires `unload_models` or `free_memory` true; the flag is
  consumed by the worker's **idle** branch (`main.py:421-424`).
  (`docs/comfyui-api.md`)

## Outstanding verification

- **`/free` release latency when idle** — call it, measure when the freed VRAM
  actually lands (the flags are consumed at the top of the worker's loop). This
  gates the guard's post-render timing assumptions.

## Why it matters

Without the guard, a heavy ComfyUI render OOMs against a loaded 14 GiB LLM. The
VRAM/OOM coordination was deliberately kept out of perch (perch only gets the
manual `/free` button) — this is the only remaining implementation work on the
inference side.
