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
class ComfySnapshot:
    running: bool
    version: str | None  # from /system_stats comfyui_version, when up
    job_id: str | None  # current running job — the cancel target
    queue_depth: int  # pending queue — the depth dots
    last_job: str | None  # checkpoint of the last job — "last job used X"
    last_error: str | None  # live-but-broken: HTTP errors from a running server
    start_log: str | None  # captured log of a failed panel-initiated start
    pending: Pending | None


@dataclass(frozen=True)
class Snapshot:
    card: CardReading
    swap: SwapSnapshot
    comfy: ComfySnapshot
