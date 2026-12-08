"""View structs — the data contract.

Snapshots are immutable and stateless: every frame the UI renders comes
fresh from a provider, never from panel-side memory. Field sources and
display mapping: `research/capabilities.md`, `specs/ui-design.md` →
Contract mapping.

`read_at` is `time.monotonic()` seconds — the provider hub picks the
freshest of the two device-wide card readings by comparing them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ModelKind(Enum):
    """Model type — drives the per-model chip icon."""

    CHAT = "chat"
    VISION = "vision"
    EMBEDDING = "embedding"
    TTS = "tts"
    ASR = "asr"


class ModelLoadState(Enum):
    IDLE = "idle"
    STARTING = "starting"
    LOADED = "loaded"


class Pending(Enum):
    """A locally-initiated action the panel is waiting on ("starting…").
    Panel-own knowledge, not machine state — the only past-tense the
    panel ever renders is one it started itself."""

    STARTING = "starting"


@dataclass(frozen=True)
class ModelInfo:
    id: str
    kind: ModelKind
    state: ModelLoadState


@dataclass(frozen=True)
class CardReading:
    """Device-wide VRAM reading (the card has no per-model numbers).
    `stale` means every source is blind — a dimmed, labeled state, never
    silence."""

    used_gib: float
    total_gib: float
    read_at: float
    stale: bool


@dataclass(frozen=True)
class SwapSnapshot:
    reachable: bool
    paused: bool
    models: tuple[ModelInfo, ...]
    version: str | None
    last_error: str | None
    pending: Pending | None


@dataclass(frozen=True)
class JobProgress:
    """Live render progress for the running job — the two-layer bar.

    `fraction` is the job-level reading: sampling work done across
    every step-reporting node (value/max summed over samplers — a
    second sampler extends the same fraction), so the green bar climbs
    monotonically to 1.0 as the render's expensive work completes.
    `steps_*` are the current node's loop, the thin amber bar. Both
    are None-free by construction: the provider only emits a
    JobProgress while /ws events for the running job's prompt_id are
    arriving, so a browser-submitted job (private progress) shows
    none of this."""

    fraction: float  # 0..1
    steps_done: int
    steps_total: int


@dataclass(frozen=True)
class ComfySnapshot:
    running: bool
    version: str | None  # from /system_stats comfyui_version, when up
    job_id: str | None  # current running job — the cancel target
    job_started_ms: int | None  # the running job's create_time (epoch ms)
    queue_depth: int  # pending queue — the depth dots
    last_job: str | None  # checkpoint of the last job — "last job used X"
    last_status: str | None  # the last job's terminal status — drives the red notice
    last_fail: str | None  # failed job's one-line cause ("node: message") — the notice body
    last_error: str | None  # live-but-broken: HTTP errors from a running server
    start_log: str | None  # captured log of a failed panel-initiated start
    pending: Pending | None
    progress: JobProgress | None  # while step events for the job reach the /ws observer


@dataclass(frozen=True)
class Snapshot:
    card: CardReading
    swap: SwapSnapshot
    comfy: ComfySnapshot
