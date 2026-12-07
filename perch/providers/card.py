"""The direct card source: nvidia-smi — the same device-wide measurement
swap's own monitor makes, taken by perch itself so the gauge stays
fresh when the services are blind. swap freezes its GPU monitor when
no model is loaded (the frozen samples age into "stale"), and ComfyUI
answers only while it runs; the direct reading closes that gap.

One poll thread, the same pattern the section providers use (push,
marshalled to the GTK main loop). A failed measurement re-emits the
last reading flagged stale with its original read time — a stale
fallback must lose the freshest pick against any live source. The one
non-HTTP provider: this is a device reading, not a service's state,
and not an intent.
"""

from __future__ import annotations

import subprocess
import threading
import time

from gi.repository import GLib

from perch import state

_POLL_S = 5.0
_CMD = ("nvidia-smi", "--query-gpu=memory.used,memory.total",
        "--format=csv,noheader,nounits")
_MIB_TO_GIB = 1.0 / 1024.0


class CardSource:
    """Polls nvidia-smi and pushes a fresh `CardReading` every cycle."""

    def __init__(self):
        self._on_reading = None
        self._stop = threading.Event()
        self._last: state.CardReading | None = None

    def start(self, on_reading) -> None:
        self._on_reading = on_reading
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        self._on_reading = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            reading = self._measure()
            if reading is not None:
                self._last = reading
                cb = self._on_reading
                if cb is not None:
                    GLib.idle_add(cb, reading)
            elif self._last is not None:
                cb = self._on_reading
                if cb is not None:
                    GLib.idle_add(cb, state.CardReading(
                        self._last.used_gib, self._last.total_gib,
                        self._last.read_at, True))  # blind: stale fallback
            self._stop.wait(_POLL_S)

    @staticmethod
    def _measure() -> state.CardReading | None:
        try:
            out = subprocess.run(
                _CMD, capture_output=True, timeout=4, text=True,
            ).stdout.strip()
            used_mib, total_mib = (
                int(v) for v in out.splitlines()[0].split(","))
        except (OSError, ValueError, IndexError,
                subprocess.SubprocessError):
            return None
        return state.CardReading(
            used_mib * _MIB_TO_GIB, total_mib * _MIB_TO_GIB,
            time.monotonic(), False)
