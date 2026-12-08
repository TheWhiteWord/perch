"""ComfyUI intent execution — subprocess and HTTP live here only.

One function per intent (`specs/ui-design.md` → Intents); `app.py`
calls these on a worker thread, never in `ui/`. ComfyUI exposes no
error surface to poll (unlike swap's activity log), so the stop path
reports its own typed feedback — the comfy-cli envelope — through the
hub, and a failed panel-initiated start reports its captured log: the
only why-did-it-fail surface there is (`docs/comfyui-api.md` →
Lifecycle, finding 4).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from perch import config, state

_BASE = "http://127.0.0.1:8188"
_TIMEOUT_S = 10
_START_WAIT_S = 30  # a start answers well inside this (~9–12 s)

_LOG_DIR = os.path.join(
    os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "perch"
)
_LOG_PATH = os.path.join(_LOG_DIR, "comfyui.log")

_RENDER_DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
    "perch", "renders",
)


# --- parse boundary (pure; unit-tested against recorded envelopes) ---


def parse_stop_envelope(stdout: str) -> tuple[str, str] | None:
    """comfy-cli writes a typed JSON envelope on stdout (and a human
    line on stderr). → (error code, message) on a refusal — the exact
    button feedback — or None when the stop succeeded."""
    error = (json.loads(stdout) or {}).get("error") or {}
    if error.get("code"):
        return error["code"], error.get("message", error["code"])
    return None


# --- intents ---


def open_comfy_ui() -> None:
    subprocess.run(["xdg-open", _BASE], check=False, timeout=_TIMEOUT_S)


def open_comfy_log() -> None:
    subprocess.run(["xdg-open", _LOG_PATH], check=False, timeout=_TIMEOUT_S)


def open_render_output(filename: str, subfolder: str) -> None:
    """A completed record's output image, in the default viewer. The
    image is fetched over `/view` into perch's cache and opened as a
    local file — the panel never learns ComfyUI's install path. A
    cached name is opened as-is: renders are immutable. A fetch that
    fails (server stopped, artifact evicted) degrades to opening the
    `/view` URL itself — the click still shows something."""
    name = os.path.basename(filename)  # server truth, path-safe anyway
    path = os.path.join(_RENDER_DIR, name)
    url = (f"{_BASE}/view?filename={urllib.parse.quote(filename)}"
           f"&subfolder={urllib.parse.quote(subfolder)}&type=output")
    if not os.path.exists(path):
        try:
            os.makedirs(_RENDER_DIR, exist_ok=True)
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
                with open(path, "wb") as fh:
                    shutil.copyfileobj(resp, fh)
        except (urllib.error.URLError, OSError):
            subprocess.run(["xdg-open", url], check=False, timeout=_TIMEOUT_S)
            return
    subprocess.run(["xdg-open", path], check=False, timeout=_TIMEOUT_S)


def cancel_job(job_id: str) -> None:
    """The cancel target comes from the snapshot's current job id."""
    req = urllib.request.Request(
        f"{_BASE}/api/jobs/{job_id}/cancel", method="POST"
    )
    with urllib.request.urlopen(req, timeout=_TIMEOUT_S):
        pass


def active_job_ids(payload: Any) -> tuple[str, ...]:
    """Every id a cancel-all must stop: the in_progress row plus the
    pending ones — the queue as /api/jobs lists it."""
    ids = []
    for job in payload.get("jobs") or []:
        if job.get("status") in ("in_progress", "pending"):
            ids.append(str(job["id"]))
    return tuple(ids)


def cancel_all_jobs() -> None:
    """The whole batch: the running job and everything still queued.
    Each id goes over the per-id cancel route — the live-verified one
    (a batch route exists upstream, source-read only). A job that
    finishes before its cancel lands stays completed: the race is
    ComfyUI's to resolve, the poll reports the truth."""
    for job_id in active_job_ids(_get_json(_BASE, "/api/jobs")):
        req = urllib.request.Request(
            f"{_BASE}/api/jobs/{job_id}/cancel", method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT_S):
                pass
        except urllib.error.HTTPError:
            pass  # vanished mid-loop: finished or dequeued already


def free() -> None:
    """Manual VRAM release. The release is async: the request succeeding
    is all this intent promises — the gauge drop comes from the
    provider's next readings, never from here."""
    body = json.dumps({"unload_models": True, "free_memory": True}).encode()
    req = urllib.request.Request(
        _BASE + "/free", data=body, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=_TIMEOUT_S):
        pass


def start(on_pending: Callable[[state.Pending | None], None],
          on_start_log: Callable[[str | None], None]) -> None:
    """Detached spawn with the output captured; the pending window
    covers the silence until :8188 answers. A timeout leaves the
    captured log linked from the section — the honest verdict is the
    stopped state the provider reports; the log holds the why."""
    if _answers():
        on_pending(None)  # came back by click time — nothing to do
        return
    on_pending(state.Pending.STARTING)
    launcher = config.comfy_launcher()
    if launcher is None:
        print(
            f"comfy start: launcher not found — set comfy_launcher in "
            f"{config.CONFIG_PATH} (searched: config, ~/.local/bin, PATH)",
            flush=True)
        on_pending(None)  # the honest verdict is the stopped state
        return
    on_start_log(None)  # a new attempt invalidates the old failure
    os.makedirs(_LOG_DIR, exist_ok=True)
    with open(_LOG_PATH, "ab") as log:
        proc = subprocess.Popen(  # start_new_session = setsid: survives perch
            [launcher], stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
    # reap when it dies: a zombie child makes comfy-cli's stop
    # verification see the pid as alive and report stop_failed for a
    # stop that worked (verified live)
    threading.Thread(target=proc.wait, daemon=True).start()
    deadline = time.monotonic() + _START_WAIT_S
    while time.monotonic() < deadline:
        if _answers():
            on_pending(None)
            return
        time.sleep(0.5)
    on_pending(None)
    on_start_log(_LOG_PATH)  # never came up


def stop() -> tuple[str, str] | None:
    """The uniform stop: kills perch-, agent- and hand-started sessions
    alike (the CLI resolves and identity-proofs the port holder).
    Returns the typed refusal for the button feedback, None on
    success."""
    cli = config.comfy_cli()
    venv = config.comfy_venv()
    if cli is None or venv is None:
        return ("comfy_cli_not_found",
                f"comfy-cli not found — set comfy_cli (and comfy_venv) in "
                f"{config.CONFIG_PATH}")
    env = dict(os.environ, VIRTUAL_ENV=venv)
    proc = subprocess.run(
        [cli, "stop", "--port", "8188"],
        capture_output=True, text=True, timeout=30, env=env,
    )
    return parse_stop_envelope(proc.stdout)


def restart(on_pending: Callable[[state.Pending | None], None],
            on_start_log: Callable[[str | None], None]) -> tuple[str, str] | None:
    """Stop, then start. A refusal that leaves the port held
    (`unverified_process`) skips the start — spawning into a held port
    would only produce a second failed server; the note says why."""
    result = stop()
    if result is not None and result[0] == "unverified_process":
        return result
    start(on_pending, on_start_log)
    return None


def _answers() -> bool:
    """A healthy ComfyUI answering — not just a port holder: an HTTP
    error means something else holds :8188 and a spawn cannot bind."""
    try:
        with urllib.request.urlopen(_BASE + "/system_stats", timeout=2):
            return True
    except urllib.error.HTTPError:
        return False
    except (urllib.error.URLError, OSError, TimeoutError):
        return False
