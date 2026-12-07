"""The snapshot-source seam.

The UI consumes `state.Snapshot` values pushed through a callback that
always fires on the GTK main thread. The mock implementation feeds the
panel now; live adapters (`providers/`, combined by `provider_hub.py`)
replace it later without touching UI code.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

from perch.state import Snapshot

SnapshotCallback = Callable[[Snapshot], None]


class Provider(ABC):
    @abstractmethod
    def start(self, on_snapshot: SnapshotCallback) -> None:
        """Begin pushing snapshots to `on_snapshot` (main thread only)."""

    @abstractmethod
    def stop(self) -> None:
        """Stop pushing and release any source of snapshots."""
