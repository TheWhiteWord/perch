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
class JobRecord:
    """A terminal render, as the records list shows it.

    Upstream row truth: status, run duration, and (failed only) the
    one-line exception. `fraction` is the last sampling progress the
    /ws observer saw for this prompt — a completed render is 1.0 by
    definition, an unobserved cancelled/failed one honestly 0.0 — and
    `steps` the last step count seen (None when the job's progress was
    private to its submitter). `model` is the checkpoint the workflow
    requested, fetched from the job detail; None until it lands.
    `output` is the first image the detail's outputs list (filename,
    subfolder, "output") — completed renders only, None when the
    workflow saved nothing. `dims` is that output's true pixel size
    (width, height), read from the image file itself via the preview
    cache (the jobs API carries no dimensions) — None while the
    prefetch has not landed, forever None without an output."""

    id: str
    status: str  # completed | failed | cancelled
    fraction: float  # 0..1
    steps: tuple[int, int] | None  # (done, total) when observed
    duration_s: int | None  # execution_end_time - execution_start_time
    model: str | None
    error: str | None  # failed only, one line ("node: message")
    output: tuple[str, str, str] | None = None  # (filename, subfolder, type)
    dims: tuple[int, int] | None = None  # the output's true (width, height)


@dataclass(frozen=True)
class JobDot:
    """One entry of the running batch, as the queue box shows it.

    `status` is the live truth: "running" for the job the sampler is
    on, "pending" for everything still queued behind it, and the
    terminal word once it lands — completed/failed/cancelled dots
    keep their colour until the batch drains."""
    id: str
    status: str  # running | pending | completed | failed | cancelled


@dataclass(frozen=True)
class ComfySnapshot:
    running: bool
    version: str | None  # from /system_stats comfyui_version, when up
    job_id: str | None  # current running job — the cancel target
    job_started_ms: int | None  # the running job's create_time (epoch ms)
    queue_depth: int  # pending queue — the depth dots
    records: tuple[JobRecord, ...]  # newest terminal renders first
    last_error: str | None  # live-but-broken: HTTP errors from a running server
    start_log: str | None  # captured log of a failed panel-initiated start
    pending: Pending | None
    progress: JobProgress | None  # while step events for the job reach the /ws observer
    batch: tuple[JobDot, ...] = ()  # the live batch, oldest first; drains to empty


@dataclass(frozen=True)
class Snapshot:
    card: CardReading
    swap: SwapSnapshot
    comfy: ComfySnapshot
