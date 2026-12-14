"""Mock provider — cycles the six render-matrix states automatically.

`PERCH_MOCK_STATE` forces one state (dev-only affordance): one of
`normal, preloading, down, paused, crash, render`, `comfy-starting`,
`comfy-start-failed`, `comfy-failed`, or `comfy-batch` (dev-only cells,
reachable only here: the pending-action window, the failed-start log
link, the records list with failed/cancelled/completed objects, and
the frozen mid-render batch moment).

`PERCH_MOCK_FILE` (the demo harness, `make demo`) replaces the named
states with a snapshot JSON — re-read every second while the demo
runs, so editing the file updates the panel on the next save; a
capture written by the live app (`PERCH_SNAPSHOT_DUMP`) replays
byte-for-byte. A read or parse error keeps the last good state and
names the field on stderr.

States mirror the approved mockup (`specs/perch_approach_b_final_candidate.html`)
with the real 7-model inventory. VRAM numbers stand in for what the two
live sources would report: fresh readings while a source is up, a stale
one when both are blind (the `crash` state).
"""

from __future__ import annotations

import json
import os
import time

from gi.repository import GLib

from perch import renders, snapshot_codec, state
from perch.provider import Provider, SnapshotCallback

# The configured inventory (`docs/inference-plane.md` → The seven models).
_INVENTORY = (
    ("embedding", state.ModelKind.EMBEDDING),
    ("qwen-27B-Q2", state.ModelKind.CHAT),
    ("qwen-27B-IQ4", state.ModelKind.CHAT),
    ("glm46v-vision", state.ModelKind.VISION),
    ("pocket_tts", state.ModelKind.TTS),
    ("qwen3_asr", state.ModelKind.ASR),
    ("qwen3_tts", state.ModelKind.TTS),
)

_CYCLE = ("normal", "preloading", "down", "paused", "crash", "render")
_PERIOD_S = 4


def _models(loaded=(), starting=()):
    states = {}
    for m in loaded:
        states[m] = state.ModelLoadState.LOADED
    for m in starting:
        states[m] = state.ModelLoadState.STARTING
    return tuple(
        state.ModelInfo(id=i, kind=k, state=states.get(i, state.ModelLoadState.IDLE))
        for i, k in _INVENTORY
    )


def _comfy(running=True, job=None, depth=0, started=None, progress=None,
           records=(), batch=()):
    return state.ComfySnapshot(
        running=running,
        version="0.34.2" if running else None,
        job_id=job,
        job_started_ms=started,
        queue_depth=depth,
        records=records,
        last_error=None,
        start_log=None,
        pending=None,
        progress=progress,
        batch=batch,
    )


_MODEL = "SDXL/JuggernautXL.safetensors"


def _cached_outputs() -> tuple[tuple[str, tuple[int, int] | None], ...]:
    """The real preview cache's entries (name, its true dimensions) —
    dev-only affordance: when the cache holds files, the mock's green
    records point at names that actually exist, so the X and the
    eraser exercise the real deletion and the icon opens the real
    copy. An empty (or missing) cache falls back to the invented
    names, as before."""
    try:
        names = sorted(name for name in os.listdir(renders.DIR)
                       if not name.endswith(".part"))
    except OSError:
        return ()
    out = []
    for name in names:
        try:
            with open(os.path.join(renders.DIR, name), "rb") as fh:
                dims = renders.image_dims(fh.read())
        except OSError:
            continue
        out.append((name, dims))
    return tuple(out)


def _record(rid, status, fraction=1.0, steps=(20, 20), duration_s=84,
            model=_MODEL, error=None, output=None, dims=None):
    if status == "completed" and output is None:
        # a completed render saved its image (the output icon's target):
        # the real cache's files round-robin by record, else the
        # invented name
        cached = _cached_outputs()
        if cached:
            name, real_dims = cached[int(rid[-2:], 16) % len(cached)]
            output = (name, "", "output")
            dims = dims or real_dims
        else:
            output = (f"ComfyUI_{int(rid[-2:], 16):05d}_.png", "", "output")
    if status == "completed" and dims is None:
        dims = (1344, 768)
    return state.JobRecord(
        id=rid, status=status, fraction=fraction, steps=steps,
        duration_s=duration_s, model=model, error=error, output=output,
        dims=dims)


def _state(name: str) -> state.Snapshot:
    now = time.monotonic()
    comfy_run = _comfy()
    if name == "normal":
        snap = state.Snapshot(
            card=state.CardReading(11.2, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding", "pocket_tts")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=comfy_run,
        )
    elif name == "preloading":
        snap = state.Snapshot(
            card=state.CardReading(11.2, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding"),
                               starting=("glm46v-vision",)),
                version="v279", last_error=None, pending=None,
            ),
            comfy=comfy_run,
        )
    elif name == "down":
        # Card reading still fresh: ComfyUI's is the always-fresh source.
        snap = state.Snapshot(
            card=state.CardReading(9.8, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=False, paused=False, models=_models(),
                version=None, last_error=None, pending=None,
            ),
            comfy=comfy_run,
        )
    elif name == "paused":
        snap = state.Snapshot(
            card=state.CardReading(3.1, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=True, models=_models(),
                version="v279", last_error=None, pending=None,
            ),
            comfy=comfy_run,
        )
    elif name == "crash":
        # ComfyUI also stopped → both card sources blind → stale reading.
        snap = state.Snapshot(
            card=state.CardReading(0.9, 16.0, now, True),
            swap=state.SwapSnapshot(
                reachable=True, paused=False, models=_models(),
                version="v279", last_error="glm46v-vision failed to start",
                pending=None,
            ),
            comfy=_comfy(running=False),
        )
    elif name == "render":
        snap = state.Snapshot(
            card=state.CardReading(14.8, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=_comfy(job="job-7c1f", depth=2,
                         started=int(time.time() * 1000) - 12_000,
                         progress=state.JobProgress(
                             fraction=0.62, steps_done=12, steps_total=20),
                         batch=(
                             state.JobDot("job-7c1f", "running"),
                             state.JobDot("job-7c1g", "pending"),
                             state.JobDot("job-7c1h", "pending"),
                         ),
                         records=(
                             _record("job-7c1d", "completed", duration_s=84),
                             _record("job-7c1c", "completed", duration_s=79,
                                     steps=(12, 12)),
                         )),
        )
    elif name == "comfy-starting":
        snap = state.Snapshot(
            card=state.CardReading(9.8, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=state.ComfySnapshot(
                running=False, version=None, job_id=None,
                job_started_ms=None, queue_depth=0, records=(),
                last_error=None, start_log=None,
                pending=state.Pending.STARTING, progress=None,
            ),
        )
    elif name == "comfy-failed":
        # dev-only: the newest terminal job failed — the red notice
        snap = state.Snapshot(
            card=state.CardReading(7.6, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=_comfy(records=(
                _record("job-7c1e", "failed", fraction=0.62, steps=(12, 20),
                        duration_s=41,
                        error="KSampler: Allocation on device 0 would "
                              "exceed allowed memory. (out of memory)"),
                _record("job-7c1d", "cancelled", fraction=0.45,
                        steps=(9, 20), duration_s=23),
                _record("job-7c1c", "completed", duration_s=79, steps=(12, 12)),
                _record("job-7c1b", "completed", duration_s=84),
                _record("job-7c1a", "completed", duration_s=91, steps=(8, 8)),
                _record("job-7c19", "completed", duration_s=102),
                # extra filler rows so the list overflows and the
                # scrollbar is visible in dev
                _record("job-7c18", "completed", duration_s=113, steps=(20, 20)),
                _record("job-7c17", "cancelled", fraction=0.3,
                        steps=(6, 20), duration_s=14),
                _record("job-7c16", "completed", duration_s=88),
                _record("job-7c15", "completed", duration_s=97, steps=(10, 10)),
            )),
        )
    elif name == "comfy-start-failed":
        # dev-only: a panel-initiated start that timed out — the
        # captured log is the only why-did-it-fail surface
        snap = state.Snapshot(
            card=state.CardReading(9.8, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=state.ComfySnapshot(
                running=False, version=None, job_id=None,
                job_started_ms=None, queue_depth=0, records=(),
                last_error=None,
                start_log="~/.local/state/perch/comfyui.log",
                pending=None, progress=None,
            ),
        )
    elif name == "comfy-batch":
        # dev-only: the frozen mid-render moment — a batch of seven
        # renders: three finished green, one cancelled and one failed
        # red, one on the sampler (ringed) with one still queued. The
        # records list mirrors the settled dots. While the queue is
        # loaded the free-VRAM slot swaps to cancel-the-batch.
        snap = state.Snapshot(
            card=state.CardReading(14.9, 16.0, now, False),
            swap=state.SwapSnapshot(
                reachable=True, paused=False,
                models=_models(loaded=("qwen-27B-IQ4", "embedding")),
                version="v279", last_error=None, pending=None,
            ),
            comfy=_comfy(job="job-7c20", depth=1,
                         started=int(time.time() * 1000) - 124_000,
                         progress=state.JobProgress(
                             fraction=0.40, steps_done=24, steps_total=60),
                         batch=(
                             state.JobDot("job-7c1a", "failed"),
                             state.JobDot("job-7c1b", "cancelled"),
                             state.JobDot("job-7c1c", "completed"),
                             state.JobDot("job-7c1d", "completed"),
                             state.JobDot("job-7c1e", "completed"),
                             state.JobDot("job-7c20", "running"),
                             state.JobDot("job-7c21", "pending"),
                         ),
                         records=(
                             _record("job-7c1e", "completed", duration_s=91,
                                     steps=(12, 12)),
                             _record("job-7c1d", "completed", duration_s=84),
                             _record("job-7c1c", "completed", duration_s=79,
                                     steps=(8, 8)),
                             _record("job-7c1b", "cancelled", fraction=0.45,
                                     steps=(9, 20), duration_s=23),
                             _record("job-7c1a", "failed", fraction=0.62,
                                     steps=(12, 20), duration_s=41,
                                     error="KSampler: Allocation on "
                                           "device 0 would exceed "
                                           "allowed memory. (out of "
                                           "memory)"),
                         )),
        )
    else:
        raise ValueError(f"unknown mock state: {name!r}")
    return snap


class MockProvider(Provider):
    """Cycles the six states on a main-loop timer; env override pins one."""

    def __init__(self):
        forced = os.environ.get("PERCH_MOCK_STATE")
        valid = _CYCLE + ("comfy-starting", "comfy-start-failed",
                           "comfy-failed", "comfy-batch")
        if forced is not None and forced not in valid:
            raise ValueError(
                f"PERCH_MOCK_STATE: unknown state {forced!r} "
                f"(valid: {', '.join(_CYCLE)}, comfy-starting, "
                f"comfy-start-failed, comfy-batch)"
            )
        # the live-editable state source (the demo harness, `make demo`):
        # a snapshot JSON re-read every tick, so editing the file while
        # the demo runs updates the panel on the next save — the named
        # states stay available when no file is given
        self._file = os.environ.get("PERCH_MOCK_FILE")
        self._forced = forced
        self._index = 0
        self._on_snapshot: SnapshotCallback | None = None
        self._timer = 0
        self._last_good: state.Snapshot | None = None

    def start(self, on_snapshot: SnapshotCallback) -> None:
        self._on_snapshot = on_snapshot
        on_snapshot(self._current())
        # the file mode reloads every tick (live editing); the cycle
        # mode advances every _PERIOD_S; a pinned state stands still
        period = 1 if self._file else _PERIOD_S
        if self._file or self._forced is None:
            self._timer = GLib.timeout_add_seconds(period, self._tick)
        if self._file is not None and self._forced is not None:
            print(f"PERCH_MOCK_FILE overrides the pinned "
                  f"PERCH_MOCK_STATE={self._forced!r}", flush=True)

    def stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._on_snapshot = None

    def _current(self) -> state.Snapshot:
        if self._file is not None:
            snap = self._file_snapshot()
            if snap is not None:
                self._last_good = snap
            return self._last_good or _state("normal")
        name = self._forced or _CYCLE[self._index]
        return _state(name)

    def _file_snapshot(self) -> state.Snapshot | None:
        """The file's snapshot, or None when it cannot be read or
        parsed (half-edited save, bad value) — the caller keeps the
        last good state and the error names the field."""
        try:
            with open(self._file, encoding="utf-8") as fh:
                return snapshot_codec.from_json(fh.read())
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(f"PERCH_MOCK_FILE: {e} — keeping the last good state",
                  flush=True)
            return None

    def _tick(self) -> bool:
        if self._file is None:
            self._index = (self._index + 1) % len(_CYCLE)
        if self._on_snapshot is not None:
            self._on_snapshot(self._current())
        return GLib.SOURCE_CONTINUE
