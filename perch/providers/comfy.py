"""Live ComfyUI adapter — state polling on :8188.

No subscription exists, and none is needed: the three tiny endpoints
poll at ~2 ms/s of one core even at 1 Hz (`docs/comfyui-api.md` →
Critical unknown 3, measured). Connection refused is the normal
stopped state, never an error; an HTTP answer that is not 200 is
"running but broken" — a foreign holder on the port or a broken
server — and the two render differently.

`vram_free` is the honest device-wide card reading (never
`torch_vram_free` — cudaMallocAsync red herring on this box), and it
is computed per request: fresh for as long as the server runs.
Checkpoint residency is invisible upstream (Critical unknown 1): the
last job's requested checkpoint is the ceiling, and it is labeled as
requested, never as loaded.

Payloads are parsed into the contract types at the boundary; unused
fields are discarded here and never reach the UI.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from gi.repository import GLib

from perch import state

_BASE = "http://127.0.0.1:8188"
_TIMEOUT_S = 5
_POLL_OPEN_S = 1.0  # panel visible: 1 Hz is free (decided, measured)
_POLL_CLOSED_S = 5.0  # tray-only

_GIB = 1024**3


@dataclass(frozen=True)
class ComfyReading:
    """What the comfy section pushes: the section snapshot plus its
    device-wide card reading (the hub picks freshest between sections).
    `card` is None while the server is down — no reading, never a fake
    one."""

    comfy: state.ComfySnapshot
    card: state.CardReading | None


# --- parse boundary (pure; unit-tested against recorded payloads) ---


def parse_system_stats(payload: Any) -> tuple[str, float, float]:
    """→ (version, used_gib, total_gib). Device 0's own vram numbers —
    device-wide, always fresh; `torch_vram_*` is never read."""
    dev = payload["devices"][0]
    used = (dev["vram_total"] - dev["vram_free"]) / _GIB
    return payload["system"]["comfyui_version"], used, dev["vram_total"] / _GIB


def parse_queue_depth(payload: Any) -> int:
    """Pending depth — the queue dots."""
    return len(payload["queue_pending"])


def parse_jobs(payload: Any) -> tuple[str | None, str | None]:
    """→ (current job id — the cancel target, last job id). `in_progress`
    marks the current one; the newest other row is the last job,
    whatever its terminal status. List order is not relied on:
    create_time decides."""
    current, last = None, None
    current_t = last_t = -1
    for job in payload.get("jobs") or []:
        t = job.get("create_time", 0)
        if job.get("status") == "in_progress":
            if t >= current_t:
                current, current_t = job["id"], t
        elif t >= last_t:
            last, last_t = job["id"], t
    return current, last


def parse_job_checkpoint(payload: Any) -> str | None:
    """The checkpoint the job's workflow requested — the
    checkpoint-loader node's `ckpt_name`. Requested, not resident."""
    nodes = (payload.get("workflow") or {}).get("prompt") or {}
    for node in nodes.values():
        if not isinstance(node, dict):
            continue
        if "checkpoint" not in str(node.get("class_type", "")).lower():
            continue
        name = (node.get("inputs") or {}).get("ckpt_name")
        if name:
            return str(name)
    return None


# --- live provider ---


def _get_json(base: str, path: str) -> Any:
    with urllib.request.urlopen(base + path, timeout=_TIMEOUT_S) as resp:
        return json.loads(resp.read().decode())


class ComfyProvider:
    """Pushes `ComfyReading`s parsed from a live ComfyUI. One background
    poll thread; every push is marshalled to the GTK main loop."""

    def __init__(self, base: str = _BASE):
        self._base = base
        self._lock = threading.Lock()
        self._on_update: Callable[[ComfyReading], None] | None = None
        self._stop = threading.Event()
        self._panel_visible = True  # the panel opens with the app
        self._running = False
        self._version: str | None = None
        self._job_id: str | None = None
        self._queue_depth = 0
        self._last_job: str | None = None
        self._last_job_id: str | None = None  # whose detail was fetched
        self._last_error: str | None = None
        self._card: state.CardReading | None = None
        # panel-own knowledge (executor-set, snapshot-borne):
        self._pending: state.Pending | None = None
        self._note: str | None = None  # typed stop feedback
        self._note_bound = False  # bound to a running value yet?
        self._note_running = False
        self._start_log: str | None = None

    def set_pending(self, pending: state.Pending | None) -> None:
        """Mark a locally-initiated start ("starting…"). Panel-own
        knowledge: the executor sets it, the server answering clears it."""
        with self._lock:
            self._pending = pending
        self._emit()

    def set_note(self, note: str | None) -> None:
        """Typed stop feedback (port_not_listening, unverified_process).
        ComfyUI has no error surface to poll, so the executor reports
        the envelope; the note clears when the running state next
        flips — it describes that transition and outlives it until the
        next one."""
        with self._lock:
            self._note = note
            self._note_bound = False
        self._emit()

    def set_start_log(self, path: str | None) -> None:
        """The captured log of a panel-initiated start that timed out
        — the only why-did-it-fail surface. A new attempt clears it;
        so does the server coming up."""
        with self._lock:
            self._start_log = path
        self._emit()

    def start(self, on_update: Callable[[ComfyReading], None]) -> None:
        self._on_update = on_update
        thread = threading.Thread(target=self._poll_loop, daemon=True)
        thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._on_update = None

    def set_panel_visible(self, visible: bool) -> None:
        """The decided cadence: 1 s polls while the panel is open,
        5 s while the app is tray-only."""
        with self._lock:
            self._panel_visible = visible

    # -- background loop --

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._poll_once()
            except (urllib.error.URLError, OSError, json.JSONDecodeError,
                    TimeoutError, KeyError, TypeError, ValueError):
                # parse/shape surprises degrade to stopped for one tick;
                # the unit tests are what keeps this branch cold
                with self._lock:
                    self._mark_stopped()
                    self._settle_panel_state()
                self._emit()
            with self._lock:
                interval = _POLL_OPEN_S if self._panel_visible else _POLL_CLOSED_S
            if self._stop.wait(interval):
                return

    def _poll_once(self) -> None:
        try:
            stats = _get_json(self._base, "/system_stats")
        except urllib.error.HTTPError as e:
            # something answers HTTP on :8188 but is not a healthy
            # ComfyUI — running-but-broken, never plain stopped
            with self._lock:
                self._running = True
                self._last_error = f"HTTP {e.code} from /system_stats"
                self._settle_panel_state()
            self._emit()
            return
        except (urllib.error.URLError, OSError, json.JSONDecodeError, TimeoutError):
            with self._lock:
                self._mark_stopped()
                self._settle_panel_state()
            self._emit()
            return

        version, used_gib, total_gib = parse_system_stats(stats)
        depth = parse_queue_depth(_get_json(self._base, "/queue"))
        current, last_id = parse_jobs(_get_json(self._base, "/api/jobs"))
        checkpoint = self._checkpoint_for(last_id)
        with self._lock:
            self._running = True
            self._version = version
            self._job_id = current
            self._queue_depth = depth
            self._last_error = None
            self._card = state.CardReading(
                used_gib, total_gib, time.monotonic(), stale=False
            )
            if last_id is None:
                # no jobs recorded (a fresh server) — nothing to name
                self._last_job, self._last_job_id = None, None
            elif checkpoint is not None:
                self._last_job, self._last_job_id = checkpoint, last_id
            self._settle_panel_state()
        self._emit()

    def _checkpoint_for(self, job_id: str | None) -> str | None:
        """Detail fetch is cached per job id and best-effort: an id
        evicted between list and detail (404) names nothing rather than
        failing the whole poll."""
        if job_id is None or job_id == self._last_job_id:
            return self._last_job
        try:
            return parse_job_checkpoint(_get_json(self._base, f"/api/jobs/{job_id}"))
        except urllib.error.HTTPError:
            return None

    def _mark_stopped(self) -> None:
        """Refused connection: the normal stopped state. `last_job`
        survives — what ran before is still true — and drops on its own
        when a restarted server's job list comes back empty."""
        self._running = False
        self._version = None
        self._job_id = None
        self._queue_depth = 0
        self._last_error = None
        self._card = None

    def _settle_panel_state(self) -> None:
        """Panel-own feedback settles against the observed state, under
        the lock. The stop note binds to the running value it was born
        into and clears on the next flip; a failed start's log clears
        when the server is up."""
        if self._note is not None:
            if not self._note_bound:
                self._note_bound = True
                self._note_running = self._running
            elif self._running != self._note_running:
                self._note, self._note_bound = None, False
        if self._running and self._start_log is not None:
            self._start_log = None

    def _emit(self) -> None:
        with self._lock:
            snap = state.ComfySnapshot(
                running=self._running,
                version=self._version,
                job_id=self._job_id,
                queue_depth=self._queue_depth,
                last_job=self._last_job,
                # the typed stop feedback outranks the poll's own error
                last_error=self._note or self._last_error,
                start_log=self._start_log,
                pending=self._pending,
            )
            card = self._card
        cb = self._on_update
        if cb is not None:
            GLib.idle_add(cb, ComfyReading(comfy=snap, card=card))
