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

## Final Brief

All steps and acceptance points verified live (2026-12-07), first
headless through the real `ProviderHub`
(`tests/inference/test-t05-provider-live.py` — snapshot-level truth),
then user-visible in the panel against the live services.

**Delivered:** `perch/providers/comfy.py` (pure parsers + one poll
thread, pushes `ComfyReading` via `GLib.idle_add`), the live hub
(`provider_hub.py`: both sections live, freshest-of-two card pick by
`read_at`, paint-once-both-answered), the cadence wiring
(`window.notify::visible` → `hub.set_panel_visible` → 1 s / 5 s), the
in-section amber live-but-broken line in `section_comfy`
(`last_error` had no surface before), 15 parser tests with 9 recorded
fixtures, and the `docs/app.md` live-sources section.

**Verified live:**

- ComfyUI down → plain stopped snapshot (no error, Start enabled);
  hand-start picked up within one cadence tick; stop picked up the
  same way (harness-driven round-trip, twice).
- Card gauge: stays fresh from ComfyUI's `vram_free` with no swap
  model loaded (7.2/15.6 with SDXL resident, 0.7/15.6 idle); after a
  stop it falls back to swap's blind reading and dims — stale only
  when both sources are blind.
- Last-job line matches `/api/jobs` truth after a real render
  (user-confirmed in the panel: "last job used SDXL/JuggernautXL");
  it survives a stop and drops honestly when a restarted server's
  job list is empty.
- Parser tests pass with no live service (28 total incl. swap's).
- Fixtures captured from a real 1-step 64×64 SDXL render submitted via
  `POST /prompt` (checkpoint genuinely loaded: 7.2 GiB delta).

**Deviation found and fixed (swap side, in-scope per step 2):** the
swap provider's no-sample card fallback stamped `read_at = now` while
flagged stale, so it beat the live comfy reading on every 5 s poll and
the card oscillated dim/undim. Blind fallbacks now keep the last
*measured* read_at (0.0 when never measured) — a stale reading can
never win the freshest pick against a live source. Recorded in
`task/notes.md`.

**Environment:** left as found — ComfyUI stopped via the designed
comfy-cli mechanism, GPU back at 472 MiB, survey outputs removed; the
panel app was left running (observer role; T06 relaunches it with
executor wiring).

## Revert

Unwire the comfy provider from the hub (back to mock); delete
`providers/comfy.py`, its tests.
