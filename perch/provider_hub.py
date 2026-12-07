"""The live provider hub — combines section providers into the one
`Snapshot` the UI renders. Section providers marshal their pushes to
the main thread themselves, so combining happens on the main loop.

The swap section is live (SSE + REST, `providers/swap.py`). The
ComfyUI section is fed a static mocked snapshot — a stand-in the
live comfy provider replaces, never panel-side bookkeeping.
"""

from __future__ import annotations

from perch import state
from perch.provider import Provider, SnapshotCallback
from perch.providers.swap import SwapProvider, SwapReading

_COMFY_MOCKED = state.ComfySnapshot(
    running=True,
    version="0.34.2",
    job_id=None,
    queue_depth=0,
    last_job="sdxl-base",
    last_error=None,
    pending=None,
)


class ProviderHub(Provider):
    def __init__(self):
        self._swap = SwapProvider()
        self._on_snapshot: SnapshotCallback | None = None

    def start(self, on_snapshot: SnapshotCallback) -> None:
        self._on_snapshot = on_snapshot
        self._swap.start(self._on_swap)

    def stop(self) -> None:
        self._swap.stop()
        self._on_snapshot = None

    def set_swap_pending(self, pending: state.Pending | None) -> None:
        """Executor hook: mark a panel-initiated swap action ("starting…")."""
        self._swap.set_pending(pending)

    def _on_swap(self, reading: SwapReading) -> None:
        if self._on_snapshot is None:
            return
        self._on_snapshot(
            state.Snapshot(card=reading.card, swap=reading.swap, comfy=_COMFY_MOCKED)
        )
