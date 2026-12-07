"""Live llama-swap adapter — SSE primary, REST backfill, performance poll.

One persistent `/api/events` connection is the primary source: its
on-connect replay is a full snapshot and `pauseChanged` is the only
surface that distinguishes paused from idle (`docs/llama-swap-api.md`
→ State payloads). REST (`/running`, `/v1/models`, `/api/version`,
activity) backfills on connect, reconnect, and keeps rows fresh while
the stream is down. `/api/performance` feeds the card gauge on its own
5 s poll; the monitor pauses while no model is loaded, so an absent
GPU series is rendered as a stale reading, never as zero.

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

_BASE = "http://127.0.0.1:8080"
_REST_TIMEOUT_S = 5
# llama-swap sends no SSE keepalive (v279): a stream silent this long is
# treated as dead and reconnected — the REST sweep covers the gap.
_SSE_TIMEOUT_S = 30
_POLL_S = 5.0
_SAMPLE_STALE_S = 12  # sample cadence is 5 s; one missed cycle is tolerated
_ACTIVITY_LIMIT = 5
_BACKOFF_S = (1, 2, 5, 10)

_GIB = 1024**3

# Verified v279 state strings: modelStatus uses stopped/starting/ready,
# /running only ever shows starting/ready.
_STATE_MAP = {
    "stopped": state.ModelLoadState.IDLE,
    "starting": state.ModelLoadState.STARTING,
    "ready": state.ModelLoadState.LOADED,
}


@dataclass(frozen=True)
class SwapReading:
    """What the swap section pushes: the section snapshot plus its
    device-wide card reading (the hub picks freshest between sections)."""

    swap: state.SwapSnapshot
    card: state.CardReading


# --- parse boundary (pure; unit-tested against recorded payloads) ---


def parse_sse_event(line: str) -> tuple[str, Any] | None:
    """One raw stream line → (event type, inner payload). The envelope's
    `data` field is a JSON string inside JSON — double parse (verified)."""
    if not line.startswith("data:"):
        return None
    envelope = json.loads(line[len("data:"):].strip())
    inner = envelope["data"]
    return envelope["type"], json.loads(inner) if isinstance(inner, str) else inner


def parse_model_status(records: Any) -> dict[str, state.ModelLoadState]:
    return {r["id"]: _STATE_MAP.get(r.get("state"), state.ModelLoadState.IDLE) for r in records}


def parse_pause(inner: Any) -> bool:
    return bool(inner.get("paused"))


def parse_version(payload: Any) -> str:
    return payload["version"]


_EXPLICIT_KINDS = {k.value: k for k in state.ModelKind}


def _kind(rec: dict) -> state.ModelKind:
    # Explicit `metadata.kind` in the swap config is authoritative —
    # it passes through to meta.llamaswap verbatim (v279
    # model_config.go: arbitrary metadata exposed through the API).
    # The heuristics below only classify models without one.
    meta = (rec.get("meta") or {}).get("llamaswap") or {}
    explicit = _EXPLICIT_KINDS.get(str(meta.get("kind", "")).lower())
    if explicit is not None:
        return explicit
    caps = rec.get("capabilities") or {}
    if caps.get("audio_transcriptions"):
        return state.ModelKind.ASR
    if caps.get("audio_speech"):
        return state.ModelKind.TTS
    if meta.get("vision"):
        return state.ModelKind.VISION
    # a model carrying no family/quant or architecture metadata at all
    # (the embedding entry before it gained an explicit kind)
    if not meta.get("family") and not rec.get("architecture"):
        return state.ModelKind.EMBEDDING
    return state.ModelKind.CHAT


def parse_inventory(payload: Any) -> dict[str, state.ModelKind]:
    return {m["id"]: _kind(m) for m in payload["data"]}


def parse_running(payload: Any) -> dict[str, state.ModelLoadState]:
    return {
        r["model"]: _STATE_MAP.get(r.get("state"), state.ModelLoadState.LOADED)
        for r in payload["running"]
    }


def parse_card(payload: Any, total_fallback: float | None) -> tuple[float, float, int] | None:
    """GPU mem series → (used_gib, total_gib, sample_epoch_ms). None only
    when the monitor has no GPU samples at all (idle since swap start).

    Verified live: after the last model unloads the nvidia-smi monitor
    pauses but the payload KEEPS the frozen samples — `t` stops
    advancing. Sample age, not series absence, is the stale signal."""
    gpu = {s["metric"]: s for s in payload["series"] if str(s["device"]).startswith("pci:")}
    used = gpu.get("gpu.mem.used")
    if used is None or not used["v"]:
        return None
    total_series = gpu.get("gpu.mem.total")
    total = total_series["v"][-1] if total_series and total_series["v"] else total_fallback
    return used["v"][-1] / _GIB, (total or 0) / _GIB, used["t"][-1]


def parse_last_error(payload: Any) -> str | None:
    """Latest activity row that carries a failure. Paused refusals are
    excluded — pause renders through its own banner; 4xx pass-throughs
    (a child's /props 404 during a successful preload) are not failures.
    Rows arrive newest-first."""
    for row in payload.get("data", []):
        msg = row.get("error_msg")
        if not msg or row.get("resp_status_code", 0) < 500 or "paused" in msg:
            continue
        return f"{row.get('model', '?')}: {msg}"
    return None


def parse_capacity(payload: Any) -> float | None:
    """`/api/hardware` → card VRAM in GiB (static per swap start)."""
    try:
        return payload["accelerators"][0]["memory"]["capacity_bytes"] / _GIB
    except (KeyError, IndexError, TypeError):
        return None


def parse_error_msg(body: str) -> str | None:
    """Swap-side errors carry `{"src":"llama-swap","error":{message}}`;
    model-engine errors pass through untouched (no src) — the panel
    attributes failures without guessing (`docs/llama-swap-api.md` →
    Error states)."""
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or payload.get("src") != "llama-swap":
        return None
    return (payload.get("error") or {}).get("message")


# --- live provider ---


def _get_json(base: str, path: str) -> Any:
    with urllib.request.urlopen(base + path, timeout=_REST_TIMEOUT_S) as resp:
        return json.loads(resp.read().decode())


class SwapProvider:
    """Pushes `SwapReading`s parsed from a live llama-swap. Background
    threads only; every push is marshalled to the GTK main loop."""

    def __init__(self, base: str = _BASE):
        self._base = base
        self._lock = threading.Lock()
        self._on_update: Callable[[SwapReading], None] | None = None
        self._stop = threading.Event()
        self._sse_connected = False
        self._sse_resp = None
        self._kinds: dict[str, state.ModelKind] = {}
        self._order: list[str] = []
        self._states: dict[str, state.ModelLoadState] = {}
        self._paused = False
        self._reachable = False
        self._version: str | None = None
        self._last_error: str | None = None
        self._pending: state.Pending | None = None
        self._card: state.CardReading | None = None
        self._total_bytes: float | None = None

    def set_pending(self, pending: state.Pending | None) -> None:
        """Mark a locally-initiated action ("starting…"). Panel-own
        knowledge: the executor sets it, the service answering clears it."""
        with self._lock:
            self._pending = pending
        self._emit()

    def start(self, on_update: Callable[[SwapReading], None]) -> None:
        self._on_update = on_update
        for target in (self._sse_loop, self._poll_loop):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            resp, self._sse_resp = self._sse_resp, None
        if resp is not None:
            try:
                resp.close()
            except OSError:
                pass
        self._on_update = None

    # -- background loops --

    def _sse_loop(self) -> None:
        backoff = 0
        while not self._stop.is_set():
            try:
                self._sse_session()
                backoff = 0
            except (urllib.error.URLError, OSError, ValueError,
                    json.JSONDecodeError, TimeoutError):
                pass
            # a dropped stream is NOT service death: the REST sweep in
            # the poll loop is the reachability arbiter, so no banner
            # flashes on the silent-stream reconnects an idle swap
            # forces (it sends no keepalive, v279)
            with self._lock:
                self._sse_connected = False
            self._emit()
            if self._stop.wait(_BACKOFF_S[min(backoff, len(_BACKOFF_S) - 1)]):
                return
            backoff += 1

    def _sse_session(self) -> None:
        req = urllib.request.Request(self._base + "/api/events")
        resp = urllib.request.urlopen(req, timeout=_SSE_TIMEOUT_S)
        with self._lock:
            self._sse_resp = resp
        try:
            self._rest_sweep()
            with self._lock:
                self._sse_connected = True
                self._reachable = True
            self._emit()
            for raw in resp:
                if self._stop.is_set():
                    return
                event = parse_sse_event(raw.decode(errors="replace").strip())
                if event is None:
                    continue
                kind, inner = event
                with self._lock:
                    if kind == "modelStatus":
                        self._states = parse_model_status(inner)
                        if not self._order:
                            self._order = [r["id"] for r in inner]
                    elif kind == "pauseChanged":
                        self._paused = parse_pause(inner)
                    else:
                        continue  # uiConfig/profileChanged/inflight/logData: unused
                self._emit()
        finally:
            with self._lock:
                if self._sse_resp is resp:
                    self._sse_resp = None
            resp.close()

    def _poll_loop(self) -> None:
        while not self._stop.wait(_POLL_S):
            try:
                self._poll_once()
            except urllib.error.HTTPError as e:
                # server up, endpoint refused — surface the why when the
                # error is swap's own, otherwise stay silent
                msg = parse_error_msg(e.read().decode(errors="replace"))
                if msg:
                    with self._lock:
                        self._last_error = msg
                        self._reachable = True
                    self._emit()
            except (urllib.error.URLError, OSError, json.JSONDecodeError, TimeoutError):
                # service death: the poll REST sweep is what turns this
                # into the unreachable state (never "idle"); only when
                # the stream is gone too — one dropped REST call while
                # the stream is alive is not death
                with self._lock:
                    if self._sse_connected:
                        continue
                    self._reachable = False
                    self._paused = False
                    self._states = {}
                    self._version = None
                self._emit()

    def _poll_once(self) -> None:
        perf = _get_json(self._base, "/api/performance")
        activity = _get_json(
            self._base, f"/api/metrics/activity?limit={_ACTIVITY_LIMIT}"
        )
        with self._lock:
            self._update_card(perf)
            self._last_error = parse_last_error(activity)
            if not self._sse_connected:
                # stream down: REST keeps rows, version and
                # reachability live until the stream reconnects
                self._reachable = True
                self._version = parse_version(_get_json(self._base, "/api/version"))
                inventory = parse_inventory(_get_json(self._base, "/v1/models"))
                running = parse_running(_get_json(self._base, "/running"))
                self._kinds = inventory
                self._order = list(inventory)
                self._states = {
                    mid: running.get(mid, state.ModelLoadState.IDLE) for mid in inventory
                }
        self._emit()

    # -- state update / emission (all under the lock) --

    def _update_card(self, perf: Any) -> None:
        read = parse_card(perf, self._total_bytes)
        if read is None:
            # monitor has never sampled (no model loaded since swap
            # start): keep the last values, labeled stale. The reading
            # keeps the last *measured* time — a blind fallback must
            # lose the freshest-of-two pick against a live source
            prev = self._card
            used = prev.used_gib if prev else 0.0
            total = prev.total_gib if prev else (self._total_bytes or 0) / _GIB
            read_at = prev.read_at if prev else 0.0
            self._card = state.CardReading(used, total, read_at, stale=True)
            return
        used_gib, total_gib, sample_ms = read
        self._total_bytes = total_gib * _GIB
        age = max(time.time() - sample_ms / 1000, 0)
        # read_at reflects the sample, not the fetch: a frozen sample
        # must lose the freshest-of-two pick against a live source
        self._card = state.CardReading(
            used_gib, total_gib, time.monotonic() - age,
            stale=age > _SAMPLE_STALE_S,
        )

    def _fetch_capacity(self) -> None:
        try:
            capacity = parse_capacity(_get_json(self._base, "/api/hardware"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError, TimeoutError):
            return
        if capacity is not None:
            with self._lock:
                self._total_bytes = capacity * _GIB

    def _rest_sweep(self) -> None:
        """Full backfill on (re)connect: kinds, version, rows, errors,
        card capacity."""
        inventory = parse_inventory(_get_json(self._base, "/v1/models"))
        version = parse_version(_get_json(self._base, "/api/version"))
        running = parse_running(_get_json(self._base, "/running"))
        activity = _get_json(
            self._base, f"/api/metrics/activity?limit={_ACTIVITY_LIMIT}"
        )
        with self._lock:
            self._kinds = inventory
            self._order = list(inventory)
            self._version = version
            self._states = {
                mid: running.get(mid, state.ModelLoadState.IDLE) for mid in inventory
            }
            self._last_error = parse_last_error(activity)
        self._fetch_capacity()

    def _emit(self) -> None:
        with self._lock:
            models = tuple(
                state.ModelInfo(
                    id=mid,
                    kind=self._kinds.get(mid, state.ModelKind.CHAT),
                    state=self._states.get(mid, state.ModelLoadState.IDLE),
                )
                for mid in self._order
            )
            snap = state.SwapSnapshot(
                reachable=self._reachable,
                paused=self._paused,
                models=models,
                version=self._version,
                last_error=self._last_error,
                pending=self._pending,
            )
            card = self._card or state.CardReading(
                0.0, (self._total_bytes or 0) / _GIB, 0.0, stale=True
            )
        cb = self._on_update
        if cb is not None:
            GLib.idle_add(cb, SwapReading(swap=snap, card=card))
