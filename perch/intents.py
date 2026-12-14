"""Typed user intents — the action half of the contract.

The UI emits these and nothing else; execution lives in `executors/`
(wired by `app.py`, never in `ui/`). The names are frozen
(`specs/ui-design.md` → Intents).
"""

from __future__ import annotations

from dataclasses import dataclass, fields


class _Intent:
    def __str__(self) -> str:
        args = ", ".join(repr(getattr(self, f.name)) for f in fields(self))
        return f"{type(self).__name__}({args})"


@dataclass(frozen=True)
class SwapStart(_Intent):
    pass


@dataclass(frozen=True)
class SwapStop(_Intent):
    pass


@dataclass(frozen=True)
class Preload(_Intent):
    id: str


@dataclass(frozen=True)
class Unload(_Intent):
    id: str


@dataclass(frozen=True)
class PauseAll(_Intent):
    pass


@dataclass(frozen=True)
class Resume(_Intent):
    pass


@dataclass(frozen=True)
class UnloadAll(_Intent):
    pass


@dataclass(frozen=True)
class OpenSwapUi(_Intent):
    pass


@dataclass(frozen=True)
class ComfyStart(_Intent):
    pass


@dataclass(frozen=True)
class ComfyStop(_Intent):
    pass


@dataclass(frozen=True)
class ComfyRestart(_Intent):
    pass


@dataclass(frozen=True)
class OpenComfyUi(_Intent):
    pass


@dataclass(frozen=True)
class OpenComfyLog(_Intent):
    pass


@dataclass(frozen=True)
class OpenRenderOutput(_Intent):
    filename: str
    subfolder: str


@dataclass(frozen=True)
class DropRenderOutput(_Intent):
    filenames: tuple[str, ...]


@dataclass(frozen=True)
class CancelJob(_Intent):
    id: str


@dataclass(frozen=True)
class CancelAllJobs(_Intent):
    pass


@dataclass(frozen=True)
class Free(_Intent):
    pass


Intent = (
    SwapStart
    | SwapStop
    | Preload
    | Unload
    | PauseAll
    | Resume
    | UnloadAll
    | OpenSwapUi
    | ComfyStart
    | ComfyStop
    | ComfyRestart
    | OpenComfyUi
    | OpenComfyLog
    | OpenRenderOutput
    | DropRenderOutput
    | CancelJob
    | CancelAllJobs
    | Free
)
