"""Swap intent execution — HTTP and OS actions live here only.

One function per intent (`specs/ui-design.md` → Intents); `app.py`
calls these on a worker thread and never in `ui/`. Every action maps
1:1 to a public llama-swap endpoint or a standard OS operation
(`research/capabilities.md`); results are reflected by the next
snapshot (the provider's SSE/activity poll surfaces failures within
seconds), so these functions log and raise, never poke UI state —
the only exception is the panel-owned pending window a swap start
initiates.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from typing import Callable

from perch import config, state

_BASE = "http://127.0.0.1:8080"
_TIMEOUT_S = 10
_HEALTH_WAIT_S = 30  # a swap start answers /health well inside this

_PORT = "8080"
_SWAP_URL = f"{_BASE}/ui"


def _request(path: str, method: str = "GET") -> None:
    """Perform the call; HTTP errors carry their own why (swap's error
    bodies are recognizable by src, handled at the provider boundary)."""
    req = urllib.request.Request(_BASE + path, method=method)
    with urllib.request.urlopen(req, timeout=_TIMEOUT_S):
        pass


def preload(model_id: str) -> None:
    """Start a model without an inference request. The child 404s the
    forwarded GET (audiocpp has no /props) — the load still happens;
    ignore the body (verified live)."""
    try:
        _request(f"/props?model={model_id}")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise


def unload(model_id: str) -> None:
    _request(f"/api/models/unload/{model_id}", method="POST")


def unload_all() -> None:
    """Kills the persistent `embedding` too — the button label says so."""
    _request("/api/models/unload", method="POST")


def pause_all() -> None:
    _request("/api/models/pause", method="POST")


def resume() -> None:
    _request("/api/models/resume", method="POST")


def open_swap_ui() -> None:
    subprocess.run(["xdg-open", _SWAP_URL], check=False, timeout=_TIMEOUT_S)


def start_daemon(on_pending: Callable[[state.Pending | None], None]) -> None:
    """Detached spawn with the production config; a pending window
    covers the silence until /health answers. Nothing starts swap
    persistently otherwise — this is the user-initiated answer."""
    if _health_answers():
        on_pending(None)  # swap came back by click time — nothing to do
        return
    directory = config.swap_dir()
    binary = config.swap_binary()
    cfg = config.swap_config()
    log_path = config.swap_log()
    if None in (directory, binary, cfg, log_path):
        print(
            f"swap start: not configured — set swap_dir (and optionally "
            f"swap_binary/swap_config/swap_log) in {config.CONFIG_PATH}",
            flush=True)
        on_pending(None)  # the honest verdict is the reachable state
        return
    on_pending(state.Pending.STARTING)
    with open(directory / log_path, "ab") as log:
        proc = subprocess.Popen(  # start_new_session = setsid: survives perch
            [binary, "-config", cfg],
            cwd=str(directory), stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
    # reap when it dies: an unreaped setsid child stays a zombie under
    # perch for the rest of perch's life (one per swap lifecycle)
    threading.Thread(target=proc.wait, daemon=True).start()
    deadline = time.monotonic() + _HEALTH_WAIT_S
    while time.monotonic() < deadline:
        if _health_answers():
            break
        time.sleep(0.5)
    on_pending(None)  # answered, or timed out: the reachable/unreachable
    #                 state the provider reports is the honest verdict


def stop_daemon() -> None:
    """SIGTERM the :8080 listener — never by name. The cmdline is
    verified before the signal, so no other llama-swap instance (the
    `bella` one on :8000) can ever be touched."""
    pid = _listener_pid()
    if pid is None:
        print("swap stop: no :8080 listener", flush=True)
        return
    try:
        cmdline = open(f"/proc/{pid}/cmdline").read()
    except OSError:
        print(f"swap stop: pid {pid} vanished before verification", flush=True)
        return
    if "llama-swap" not in cmdline:
        print(f"swap stop: pid {pid} is not llama-swap — refused", flush=True)
        return
    os.kill(pid, signal.SIGTERM)


def _health_answers() -> bool:
    try:
        with urllib.request.urlopen(_BASE + "/health", timeout=2):
            return True
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def _listener_pid() -> int | None:
    out = subprocess.run(
        ["ss", "-ltnp"], capture_output=True, text=True, timeout=_TIMEOUT_S
    ).stdout
    for line in out.splitlines():
        if f":{_PORT} " in line or line.rstrip().endswith(f":{_PORT}"):
            match = re.search(r"pid=(\d+)", line)
            if match:
                return int(match.group(1))
    return None
