# T05 — ComfyUI provider + parser tests (Stage 3, part 1)

**Stage:** 3 — ComfyUI backend (`task/integration-plan.md`)
**Source docs:** `research/capabilities.md`, `docs/comfyui-api.md` (payloads,
honesty rules), `task/integration-plan.md` → Practices.

## Objective

Live ComfyUI state flows into the panel: a polling provider parsed into
`ComfySnapshot`, the freshest-card pick active in the hub, parser tests.

## Preconditions

- T03 merged (hub exists).

## Steps

1. `perch/providers/comfy.py` — poll `:8188` off the main thread:
   - liveness: port check or `GET /system_stats` (no `/health` exists);
     connection refused → **stopped** (normal state, not an error).
   - `GET /system_stats` → running light + `vram_free`/`vram_total`
     (**never `torch_vram_free`** — red herring on this box), tagged with
     read time for the freshest pick.
   - `GET /queue` → queue depth dots.
   - `GET /api/jobs` → current job id (cancel target) + last job;
     `GET /api/jobs/{id}` → last job's checkpoint name — rendered only as
     "last job used X".
   - Cadence: 1 s while the panel is open, 5 s while closed (decided).
   - Unknown paths return bare 404s — an HTTP error from a live ComfyUI is
     "running but broken", distinct from refused (stopped).
2. `perch/provider_hub.py`: the card gauge takes the freshest of the two
   readings (swap `/api/performance` vs ComfyUI `vram_free`, by read time);
   stale only when both are blind; the stale dimming honors it.
3. `tests/unit/` — parser tests with recorded payloads (idle
   `system_stats`, `/queue` idle + running, `/api/jobs` list + job detail).

## Acceptance (live)

- ComfyUI down → normal stopped state with Start enabled; starting it by
  hand shows the section go live within one cadence tick.
- Card gauge stays live while ComfyUI runs even with no swap model loaded;
  dims only when both are idle.
- Last-job line matches `/api/jobs` after a render (user-visible check).
- Parser tests pass with no live service.

## Revert

Unwire the comfy provider from the hub (back to mock); delete
`providers/comfy.py`, its tests.
