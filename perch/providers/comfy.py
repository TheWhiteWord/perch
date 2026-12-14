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
Checkpoint residency is invisible upstream (Critical unknown 1): a
job record's checkpoint is the one its workflow *requested* — labeled
as requested, never as loaded. The records list is server truth: the
newest terminal jobs `/api/jobs` still remembers, newest first; what
the panel adds is only what it observed of each render (the frozen
bar) and a view-side dismissal set.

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

from perch import renders, state
from perch.providers import comfy_ws

_BASE = "http://127.0.0.1:8188"
_TIMEOUT_S = 5
_POLL_OPEN_S = 1.0  # panel visible: 1 Hz is free (decided, measured)
_POLL_CLOSED_S = 5.0  # tray-only

_GIB = 1024**3

# statuses a job may end with; `pending` rows have not run and must
# never appear as records (live 2026-12-08: a pending row is the
# newest in the list while a render holds the queue)
_TERMINAL = ("completed", "failed", "cancelled")
# how many terminal renders the snapshot carries — the records list
# shows five before scrolling; the window leaves dismissal headroom
_MAX_RECORDS = 10
# how long a fully drained batch keeps its all-settled box on screen —
# the batch's summary moment, then it goes
_BATCH_LINGER_S = 6.0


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


def parse_jobs(payload: Any) -> tuple[str | None, int | None, tuple]:
    """→ (current job id — the cancel target, its create_time in epoch
    ms — the elapsed timer source, newest-terminal-first records).
    `pending` rows are skipped: they have not run and are no one's
    record. List order is not relied on: create_time decides."""
    current, current_t = None, -1
    started: int | None = None
    records = []
    for job in payload.get("jobs") or []:
        t = job.get("create_time", 0)
        status = job.get("status")
        if status == "in_progress":
            if t >= current_t:
                current, current_t, started = job["id"], t, job.get("create_time")
        elif status in _TERMINAL:
            records.append((t, parse_job_record(job)))
    records.sort(key=lambda pair: pair[0], reverse=True)
    return current, started, tuple(rec for _t, rec in records[:_MAX_RECORDS])


def parse_live_jobs(payload: Any) -> tuple[state.JobDot, ...]:
    """The non-terminal rows → batch dots, oldest submission first:
    the running job (the ring) followed by everything queued behind
    it. `in_progress` becomes "running" — the dot vocabulary."""
    live = []
    for job in payload.get("jobs") or []:
        status = job.get("status")
        if status in ("in_progress", "pending"):
            live.append((job.get("create_time", 0),
                         state.JobDot(str(job["id"]), "running"
                                      if status == "in_progress" else "pending")))
    live.sort(key=lambda pair: pair[0])
    return tuple(dot for _t, dot in live)


def parse_job_record(job: Any) -> state.JobRecord:
    """A terminal row → the record's row truth. Failed rows carry the
    full `execution_error` (exception_message/exception_type/
    node_type, live-verified 2026-12-08); cancelled and completed rows
    carry none. The message is collapsed to one line — the record is a
    compact row and the full text lives in ComfyUI's own UI. A
    completed render is fraction 1.0 by definition (sampling is done);
    any other ending starts at 0.0 and is replaced by the last
    progress the observer saw for that prompt."""
    err = job.get("execution_error") or {}
    message = " ".join(str(err.get("exception_message") or "").split())
    node = str(err["node_type"]) if err.get("node_type") else None
    start, end = job.get("execution_start_time"), job.get("execution_end_time")
    duration = int((end - start) / 1000) if start and end and end >= start else None
    return state.JobRecord(
        id=str(job["id"]),
        status=str(job["status"]),
        fraction=1.0 if job["status"] == "completed" else 0.0,
        steps=None,
        duration_s=duration,
        model=None,
        error=(f"{node}: {message}" if node and message
               else (message or None)) if job["status"] == "failed" else None,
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


def parse_job_output(payload: Any) -> tuple[str, str, str] | None:
    """The job's first saved output image → (filename, subfolder,
    "output"). `outputs` maps output-node ids to their artifacts
    (live-verified shape: node → {"images": [{filename, subfolder,
    type}]}); only type "output" is a durable render — temp/preview
    artifacts are addressed to the submitter and vanish. A workflow
    that saved nothing (or a failed run) yields None: no icon."""
    if not isinstance(payload, dict):
        return None
    for node in (payload.get("outputs") or {}).values():
        if not isinstance(node, dict):
            continue
        for image in node.get("images") or []:
            if (isinstance(image, dict) and image.get("type") == "output"
                    and image.get("filename")):
                return (str(image["filename"]),
                        str(image.get("subfolder") or ""), "output")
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
        self._records: tuple = ()
        self._last_error: str | None = None
        self._card: state.CardReading | None = None
        # last sampling progress the /ws observer saw, per prompt —
        # the live view is the running prompt's entry, the frozen bar
        # of a terminal record is its last one; bounded by insertion
        self._observed: dict[str, state.JobProgress] = {}
        self._observed_order: list[str] = []
        # the live batch as the queue box shows it, plus when it
        # finished draining — the all-settled box lingers from that
        # stamp, then goes
        self._batch: tuple[state.JobDot, ...] = ()
        self._drained_at: float | None = None
        # requested checkpoint, saved output, and the output's true
        # dimensions per job id, from the detail fetch plus the
        # preview prefetch — pruned to the ids the records window
        # still shows
        self._details: dict[str, tuple[str | None,
                                       tuple[str, str, str] | None,
                                       tuple[int, int] | None]] = {}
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
        jobs_payload = _get_json(self._base, "/api/jobs")
        current, started_ms, records = parse_jobs(jobs_payload)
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
            self._records = self._enrich(records)
            self._batch = self._update_batch(
                parse_live_jobs(jobs_payload), self._records)
            self._settle_panel_state()
        self._emit()

    def _update_batch(self, live: tuple[state.JobDot, ...],
                      records: tuple) -> tuple[state.JobDot, ...]:
        """The queue box's truth: the batch as it drains. Live rows
        join by id (a submit mid-batch is part of the batch); a
        member that finishes keeps its dot — settled to its terminal
        colour from the records list. Once nothing is left to run the
        settled dots linger as the batch's summary, then the box
        disappears and the next queue starts fresh. Order is
        submission order: oldest first, the running dot wherever its
        turn is."""
        settled = {rec.id: rec.status for rec in records}
        known = {d.id for d in self._batch}
        live_status = {d.id: d.status for d in live}
        out = []
        for d in self._batch:
            if d.id in live_status:
                out.append(state.JobDot(d.id, live_status[d.id]))
            elif d.id in settled:
                out.append(state.JobDot(d.id, settled[d.id]))
            # else: gone server-side with no trace (a dequeued pending
            # cancel leaves no history row) — its dot drops out
        out.extend(d for d in live if d.id not in known)
        batch = tuple(out)
        if not batch:
            self._drained_at = None
            return ()
        if any(d.status in ("running", "pending") for d in batch):
            self._drained_at = None
            return batch
        # drained: the all-settled row lingers as the batch's summary
        # (a submit mid-linger simply makes it live again), then goes
        if self._drained_at is None:
            self._drained_at = time.monotonic()
        if time.monotonic() - self._drained_at >= _BATCH_LINGER_S:
            self._drained_at = None
            return ()
        return batch

    def _enrich(self, records: tuple) -> tuple:
        """Row truth + what perch observed, per record: the frozen
        fraction and step count from the /ws observer (a completed
        render is 1.0 by definition; an unobserved ending honestly
        0.0), and the requested checkpoint, the saved output image,
        and its true pixel size from the detail fetch (cached per id,
        best-effort: a 404 names nothing and opens nothing). Runs
        under the lock from the poll thread."""
        out = []
        for rec in records:
            model, output, dims = self._detail_for(rec.id)
            obs = self._observed.get(rec.id)
            fraction = (1.0 if rec.status == "completed"
                        else obs.fraction if obs is not None else 0.0)
            steps = ((obs.steps_done, obs.steps_total)
                     if obs is not None and obs.steps_total else None)
            out.append(state.JobRecord(
                id=rec.id, status=rec.status, fraction=fraction,
                steps=steps, duration_s=rec.duration_s,
                model=model, error=rec.error, output=output, dims=dims))
        shown = {rec.id for rec in records}
        self._details = {jid: d for jid, d in self._details.items()
                         if jid in shown}
        return tuple(out)

    def _detail_for(self, job_id: str) -> tuple[str | None,
                                                tuple[str, str, str] | None,
                                                tuple[int, int] | None]:
        """(requested checkpoint, saved output, its true dimensions)
        from the job detail plus the preview prefetch — one detail
        fetch answers name and image, cached for the record's life.
        The dimensions need the image file itself (the jobs API
        carries none), so the prefetch also fills the preview cache
        the output icon opens; retried each poll while it has not
        landed, never blocking on failure."""
        entry = self._details.get(job_id)
        if entry is None:
            detail = None
            try:
                detail = _get_json(self._base, f"/api/jobs/{job_id}")
            except urllib.error.HTTPError:
                pass  # evicted between list and detail: no name, no image
            entry = (parse_job_checkpoint(detail) if detail else None,
                     parse_job_output(detail) if detail else None,
                     None)
        model, output, dims = entry
        if output is not None and dims is None:
            got = renders.preview(output[0], output[1], self._base)
            if got is not None:
                dims = got[1]
            self._details[job_id] = (model, output, dims)
        return model, output, dims

    def _mark_stopped(self) -> None:
        """Refused connection: the normal stopped state. The records
        survive — what ran before is still true — and drop on their own
        when a restarted server's job list comes back empty."""
        self._running = False
        self._version = None
        self._job_id = None
        self._job_started_ms = None
        self._queue_depth = 0
        self._last_error = None
        self._card = None
        # the batch dies with the server — whatever ran is in the
        # records, the queue behind it is gone; no linger for a dead
        # server
        self._batch = ()
        self._drained_at = None

    def _on_ws_text(self, message: str) -> None:
        """One `/ws` text message → the per-prompt observed progress.
        Only `progress` (the current node's steps) and `progress_state`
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
                    prev = self._observed.get(pid)
                    self._remember(pid, state.JobProgress(
                        fraction=prev.fraction if prev else 0.0,
                        steps_done=value, steps_total=max_))
            elif kind == "progress_state":
                pid, fraction = parse_progress_state(event["data"])
                with self._lock:
                    prev = self._observed.get(pid)
                    self._remember(pid, state.JobProgress(
                        fraction=fraction,
                        steps_done=prev.steps_done if prev else 0,
                        steps_total=prev.steps_total if prev else 0))
            else:
                return
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return
        self._emit()

    def _remember(self, pid: str, progress: state.JobProgress) -> None:
        """Store the prompt's freshest progress, bounded by insertion —
        the tail of a long history costs the panel nothing."""
        if pid in self._observed:
            self._observed_order.remove(pid)
        self._observed[pid] = progress
        self._observed_order.append(pid)
        while len(self._observed_order) > 16:
            oldest = self._observed_order.pop(0)
            self._observed.pop(oldest, None)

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
                records=self._records,
                # the typed stop feedback outranks the poll's own error
                last_error=self._note or self._last_error,
                start_log=self._start_log,
                pending=self._pending,
                # the live view is the running prompt's own entry —
                # events for any other prompt (a stale render, a
                # foreign submission) never reach the UI
                progress=(self._observed.get(self._job_id)
                          if self._running and self._job_id else None),
                batch=self._batch,
            )
            card = self._card
        cb = self._on_update
        if cb is not None:
            GLib.idle_add(cb, ComfyReading(comfy=snap, card=card))
