"""The live provider hub — combines section providers into the one
`Snapshot` the UI renders. Section providers marshal their pushes to
the GTK main loop themselves, so combining happens on the main loop.

Both sections are live: swap (SSE + REST, `providers/swap.py`) and
ComfyUI (polling, `providers/comfy.py`). The card gauge is the freshest
of the device-wide readings by read time, and the direct nvidia-smi
source (`providers/card.py`) is the primary: it answers with the
services down or frozen, so the gauge only goes stale when every source
is blind. The two service readings are fallback.
"""

from __future__ import annotations

import os

from perch import snapshot_codec, state
from perch.provider import Provider, SnapshotCallback
from perch.providers.card import CardSource
from perch.providers.comfy import ComfyProvider, ComfyReading
from perch.providers.swap import SwapProvider, SwapReading


class ProviderHub(Provider):
    def __init__(self):
        self._swap = SwapProvider()
        self._comfy = ComfyProvider()
        self._card = CardSource()
        self._on_snapshot: SnapshotCallback | None = None
        # dev affordance: PERCH_SNAPSHOT_DUMP=<path> writes every
        # combined snapshot as JSON (atomically, once per push) — a
        # capture to seed the demo (`make demo`, tests/README.md);
        # absent by default, the live app never writes it
        self._dump = os.environ.get("PERCH_SNAPSHOT_DUMP")
        self._swap_reading: SwapReading | None = None
        self._comfy_reading: ComfyReading | None = None
        self._card_direct: state.CardReading | None = None

    def start(self, on_snapshot: SnapshotCallback) -> None:
        self._on_snapshot = on_snapshot
        self._swap.start(self._on_swap)
        self._comfy.start(self._on_comfy)
        self._card.start(self._on_card)

    def stop(self) -> None:
        self._swap.stop()
        self._comfy.stop()
        self._card.stop()
        self._on_snapshot = None

    def set_swap_pending(self, pending: state.Pending | None) -> None:
        """Executor hook: mark a panel-initiated swap action ("starting…")."""
        self._swap.set_pending(pending)

    def set_comfy_pending(self, pending: state.Pending | None) -> None:
        """Executor hook: mark a panel-initiated comfy start."""
        self._comfy.set_pending(pending)

    def set_comfy_note(self, note: str | None) -> None:
        """Executor hook: typed stop feedback (the comfy-cli envelope —
        ComfyUI has no error surface to poll)."""
        self._comfy.set_note(note)

    def set_comfy_start_log(self, path: str | None) -> None:
        """Executor hook: the captured log of a failed panel-initiated
        start — the logs disclosure links to it."""
        self._comfy.set_start_log(path)

    def set_panel_visible(self, visible: bool) -> None:
        """The decided comfy cadence: 1 s polls while the panel is
        open, 5 s while the app is tray-only."""
        self._comfy.set_panel_visible(visible)

    def _on_swap(self, reading: SwapReading) -> None:
        self._swap_reading = reading
        self._emit()

    def _on_comfy(self, reading: ComfyReading) -> None:
        self._comfy_reading = reading
        self._emit()

    def _on_card(self, reading: state.CardReading) -> None:
        self._card_direct = reading
        self._emit()

    def _emit(self) -> None:
        cb = self._on_snapshot
        swap, comfy = self._swap_reading, self._comfy_reading
        if cb is None or swap is None or comfy is None:
            return  # paint once both sections have answered once —
            # neither section's unknown may render as its failure state
        snap = state.Snapshot(
            card=self._freshest(swap.card, comfy.card, self._card_direct),
            swap=swap.swap,
            comfy=comfy.comfy,
        )
        if self._dump:
            try:
                snapshot_codec.write_atomic(self._dump, snap)
            except OSError as e:  # unwritable path: say it once per push
                print(f"PERCH_SNAPSHOT_DUMP: {e}", flush=True)
        cb(snap)

    @staticmethod
    def _freshest(swap_card: state.CardReading,
                  comfy_card: state.CardReading | None,
                  direct: state.CardReading | None) -> state.CardReading:
        candidates = [swap_card]  # swap always carries one (stale-flagged
        if comfy_card is not None:  # when frozen) — the fallback floor
            candidates.append(comfy_card)
        if direct is not None:
            candidates.append(direct)
        return max(candidates, key=lambda r: r.read_at)
