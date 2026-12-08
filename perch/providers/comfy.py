"""Live ComfyUI adapter — 1 Hz polling on :8188 plus a receive-only
`/ws` observer for render progress.

The poll owns every state the panel shows; the websocket adds only
what no endpoint exposes: per-step render progress. ComfyUI addresses
progress events to the submitting client, so the observer sees them
only when the submitter sent no client_id (API/MCP submissions —
source-verified 0.34.2 in `providers/comfy_ws.py`, live-verified in
`docs/comfyui-api.md`); browser-submitted jobs degrade to elapsed time
and queue dots, never a faked bar. Polling cost is measured free
(`docs/comfyui-api.md` → Critical unknown 3): the three tiny endpoints
poll at ~2 ms/s of one core even at 1 Hz. Connection refused is the
normal stopped state, never an error; an HTTP answer that is not 200 is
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
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from gi.repository import GLib

from perch import state
from perch.providers import comfy_ws

_BASE = "http://127.0.0.1:8188"
_TIMEOUT_S = 5
_POLL_OPEN_S = 1.0  # panel visible: 1 Hz is free (decided, measured)
_POLL_CLOSED_S = 5.0  # tray-only

_GIB = 1024**3

# statuses a job may end with; `pending` rows have not run and must
# never wear the "last job" label (live 2026-12-08: a pending row is
# the newest in the list while a render holds the queue)
_TERMINAL = ("completed", "failed", "cancelled")


@dataclass(frozen=True)
class LastJob:
    """The newest terminal job — the honest "last job". `error` is the
    failed job's exception message (whitespace-collapsed; the banner
    ellipsizes and the full text lives upstream), `node` the failing
    node type. A cancelled job carries neither (live-verified)."""

    id: str
    status: str
    node: str | None
    error: str | None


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


def parse_jobs(payload: Any) -> tuple[str | None, int | None, LastJob | None]:
    """→ (current job id — the cancel target, its create_time in epoch
    ms — the elapsed timer source, the newest *terminal* job). A
    `pending` row is skipped: it has not run, so it is nobody's "last
    job". List order is not relied on: create_time decides."""
    current, last = None, None
    current_t = last_t = -1
    started: int | None = None
    for job in payload.get("jobs") or []:
        t = job.get("create_time", 0)
        status = job.get("status")
        if status == "in_progress":
            if t >= current_t:
                current, current_t, started = job["id"], t, job.get("create_time")
        elif status in _TERMINAL and t >= last_t:
            last, last_t = _last_job(job), t
    return current, started, last


def _last_job(job: Any) -> LastJob:
    """A terminal row → LastJob. Failed rows carry the full
    `execution_error` (exception_message/exception_type/node_type,
    live-verified 2026-12-08); cancelled and completed rows carry
    none. The message is collapsed to one line — the notice is a
    banner, and the full text lives in ComfyUI's own UI."""
    err = job.get("execution_error") or {}
    message = " ".join(str(err.get("exception_message") or "").split())
    return LastJob(
        id=str(job["id"]),
        status=str(job["status"]),
        node=(str(err["node_type"]) if err.get("node_type") else None),
        error=(message or None),
    )


def parse_progress(payload: Any) -> tuple[str, int, int]:
    """/ws `progress` event → (prompt_id, value, max) — the current
    node's step loop (the amber bar). Negative or zero max never
    happens from the tqdm-style hook (source-verified 0.34.2); a bad
    shape is a parse error like any other."""
    return str(payload["prompt_id"]), int(payload["value"]), int(payload["max"])


def parse_progress_state(payload: Any) -> tuple[str, float]:
    """/ws `progress_state` event → (prompt_id, sampling-work
    fraction). Every started node appears in the event — loaders and
    decoders at value/max 1.0, samplers at their step count
    (live-verified 0.34.2: states `running`/`finished`, a finished
    sampler reports value == max). The job bar divides summed steps by
    summed step-counts over the step-reporting nodes (`max > 1`)
    only: ComfyUI caches unchanged prefix nodes, so on a re-render
    only the sampler re-executes and the event carries nothing else —
    any node-count denominator would read 14% at 95% done (live
    2026-12-08). Trivial nodes carry no render time worth showing;
    a second sampler (hires fix) extends the same fraction."""
    done = total = 0
    for n in payload["nodes"].values():
        max_ = int(n["max"])
        if max_ > 1:
            done += int(n["value"])
            total += max_
    return str(payload["prompt_id"]), (min(done / total, 1.0) if total else 0.0)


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
        self._job_started_ms: int | None = None
        self._queue_depth = 0
        self._last_job: str | None = None
        self._last_job_id: str | None = None  # whose detail was fetched
        self._last_status: str | None = None  # the last job's terminal status
        self._last_fail: str | None = None  # failed job's one-line cause
        self._last_error: str | None = None
        self._card: state.CardReading | None = None
        # live progress from the /ws observer, keyed by the prompt it
        # belongs to; the snapshot carries it only while that prompt is
        # the polled running job (see _emit)
        self._progress: state.JobProgress | None = None
        self._progress_pid: str | None = None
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
        parts = urllib.parse.urlsplit(self._base)
        host = parts.hostname or "127.0.0.1"
        port = parts.port or 80
        for target in (self._poll_loop,
                       lambda: comfy_ws.observe(host, port, self._on_ws_text,
                                                self._stop)):
            thread = threading.Thread(target=target, daemon=True)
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
        current, started_ms, last = parse_jobs(_get_json(self._base, "/api/jobs"))
        last_id = last.id if last is not None else None
        checkpoint = self._checkpoint_for(last_id)
        with self._lock:
            self._running = True
            self._version = version
            self._job_id = current
            self._job_started_ms = started_ms
            self._queue_depth = depth
            self._last_error = None
            self._card = state.CardReading(
                used_gib, total_gib, time.monotonic(), stale=False
            )
            if last is None:
                # no terminal job recorded (a fresh server) — nothing
                # to name, no outcome to report
                (self._last_job, self._last_job_id, self._last_status,
                 self._last_fail) = None, None, None, None
            else:
                if checkpoint is not None:
                    self._last_job, self._last_job_id = checkpoint, last.id
                self._last_status = last.status
                self._last_fail = (
                    f"{last.node}: {last.error}" if last.node and last.error
                    else (last.error or last.node))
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
        """Refused connection: the normal stopped state. The last-job
        line and its outcome survive — what ran before is still true —
        and drop on their own when a restarted server's job list comes
        back empty."""
        self._running = False
        self._version = None
        self._job_id = None
        self._job_started_ms = None
        self._queue_depth = 0
        self._last_error = None
        self._card = None

    def _on_ws_text(self, message: str) -> None:
        """One `/ws` text message → parsed progress fields. Only
        `progress` (the current node's steps) and `progress_state`
        (all reporting nodes) carry render progress; the `status`
        broadcasts duplicate what the poll already reads. Events arrive
        up to a poll tick before `/api/jobs` shows the job, so they are
        stored keyed by prompt and gated at emit time, never dropped.
        A shape surprise is ignored for one message — the next event of
        the same render replaces it (and the unit tests keep this
        branch cold)."""
        try:
            event = json.loads(message)
            kind = event.get("type")
            if kind == "progress":
                pid, value, max_ = parse_progress(event["data"])
                with self._lock:
                    fraction = (self._progress.fraction
                                if self._progress_pid == pid else 0.0)
                    self._progress = state.JobProgress(
                        fraction=fraction, steps_done=value, steps_total=max_)
                    self._progress_pid = pid
            elif kind == "progress_state":
                pid, fraction = parse_progress_state(event["data"])
                with self._lock:
                    steps_done, steps_total = (
                        (self._progress.steps_done, self._progress.steps_total)
                        if self._progress_pid == pid else (0, 0))
                    self._progress = state.JobProgress(
                        fraction=fraction,
                        steps_done=steps_done, steps_total=steps_total)
                    self._progress_pid = pid
            else:
                return
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return
        self._emit()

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
                job_started_ms=self._job_started_ms,
                queue_depth=self._queue_depth,
                last_job=self._last_job,
                last_status=self._last_status,
                last_fail=self._last_fail,
                # the typed stop feedback outranks the poll's own error
                last_error=self._note or self._last_error,
                start_log=self._start_log,
                pending=self._pending,
                # progress shows only for the polled running job —
                # events for any other prompt (a stale render, a
                # foreign submission) never reach the UI
                progress=(self._progress
                          if self._running and self._progress_pid == self._job_id
                          else None),
            )
            card = self._card
        cb = self._on_update
        if cb is not None:
            GLib.idle_add(cb, ComfyReading(comfy=snap, card=card))
