"""T06 live acceptance probe (headless): drives the comfy executors
and the hub hooks exactly as `app.py` wires them, against the live
machine. Prints snapshot deltas plus its own verification lines.

Sequence: quiet-port stop feedback -> panel-initiated start (pending
window) -> real render -> cancel mid-job -> free (release latency) ->
restart round-trip -> stop -> failed start into a held port (captured
log + unverified_process refusal) -> note/start_log settling.
"""
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, "/mnt/AI/Projects/perch")
from gi.repository import GLib  # noqa: E402

from perch.executors import comfy as comfy_exec  # noqa: E402
from perch.provider_hub import ProviderHub  # noqa: E402

HUB = ProviderHub()
SNAP = [None]
COUNT = [0]
BASE = "http://127.0.0.1:8188"
RENDER = {
    "client_id": "perch-t06-survey",
    "prompt": {
        "3": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": "SDXL/JuggernautXL.safetensors"}},
        "4": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "5": {"class_type": "KSampler",
              "inputs": {"seed": 7, "steps": 20, "cfg": 1.0,
                         "sampler_name": "euler", "scheduler": "simple",
                         "denoise": 1.0, "model": ["3", 0],
                         "positive": ["6", 0], "negative": ["6", 0],
                         "latent_image": ["4", 0]}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "a slow render for cancel testing",
                         "clip": ["3", 1]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["5", 0], "vae": ["3", 2]}},
        "7": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "perch_t06",
                          "images": ["8", 0]}},
    },
}


def say(msg):
    print(f"== {msg}", flush=True)


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=5) as r:
        return r.status, json.loads(r.read().decode())


def on_snap(snap):
    COUNT[0] += 1
    SNAP[0] = snap
    key = (
        round(snap.card.used_gib, 2), snap.card.stale,
        snap.comfy.running, snap.comfy.version, snap.comfy.job_id,
        snap.comfy.queue_depth, snap.comfy.last_job,
        snap.comfy.last_error, snap.comfy.start_log, snap.comfy.pending,
    )
    print(f"[{COUNT[0]:3d}] card={snap.card.used_gib:.2f}"
          f" stale={snap.card.stale}"
          f" | comfy run={snap.comfy.running} job={snap.comfy.job_id}"
          f" q={snap.comfy.queue_depth} last={snap.comfy.last_job}"
          f" err={snap.comfy.last_error}"
          f" start_log={snap.comfy.start_log}"
          f" pending={snap.comfy.pending}", flush=True)


def wait_for(predicate, timeout, what):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            say(f"{what}: yes")
            return True
        time.sleep(0.5)
    say(f"{what}: TIMEOUT after {timeout}s")
    return False


def comfy_up():
    try:
        get("/system_stats")
        return True
    except Exception:
        return False


def actor():
    # 1. quiet-port stop: exact typed feedback, not a spinner
    say("1. stop() with the port quiet")
    result = comfy_exec.stop()
    say(f"   envelope feedback: {result}")
    if result is not None:
        HUB.set_comfy_note(result[1])
        wait_for(lambda: SNAP[0] is not None
                  and SNAP[0].comfy.last_error == result[1], 5,
                 "   note visible in snapshot while stopped")

    # 2. panel-initiated start: pending window, then live
    say("2. start() from stopped")
    comfy_exec.start(HUB.set_comfy_pending, HUB.set_comfy_start_log)
    wait_for(comfy_up, 40, "   comfy up")
    wait_for(lambda: SNAP[0] is not None and SNAP[0].comfy.pending is None
             and SNAP[0].comfy.start_log is None, 5,
             "   pending cleared, no start log")

    # 3. real render -> cancel mid-job
    say("3. submit 20-step 1024px render, cancel it")
    req = urllib.request.Request(
        BASE + "/prompt", data=json.dumps(RENDER).encode(),
        headers={"Content-Type": "application/json"})
    prompt_id = json.loads(urllib.request.urlopen(req).read())["prompt_id"]
    job_id = None
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            _s, jobs = get("/api/jobs")
        except Exception:
            time.sleep(0.3)
            continue
        for j in jobs.get("jobs") or []:
            if j["status"] == "in_progress":
                job_id = j["id"]
        if job_id:
            break
        time.sleep(0.2)
    say(f"   in_progress job: {job_id} (prompt {prompt_id[:8]})")
    time.sleep(2)  # let it get past startup
    try:
        with urllib.request.urlopen(urllib.request.Request(
                f"{BASE}/api/jobs/{job_id}/cancel", method="POST"), timeout=5) as r:
            say(f"   cancel HTTP {r.status} body={r.read().decode()[:120]!r}")
    except urllib.error.HTTPError as e:
        say(f"   cancel HTTP {e.code} body={e.read().decode()[:120]!r}")
    # watch the job to its terminal state
    status = None
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            _s, jobs = get("/api/jobs")
        except Exception:
            time.sleep(0.3)
            continue
        row = next((j for j in jobs.get("jobs") or [] if j["id"] == job_id), None)
        status = row["status"] if row else "gone"
        if status != "in_progress":
            break
        time.sleep(0.5)
    say(f"   job terminal status after cancel: {status}")

    # 4. free: async release, gauge drop measured from the provider side
    say("4. free() after the render")
    _s, before = get("/system_stats")
    used0 = (before["devices"][0]["vram_total"] - before["devices"][0]["vram_free"]) / 2**30
    try:
        with urllib.request.urlopen(urllib.request.Request(
                BASE + "/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                headers={"Content-Type": "application/json"}), timeout=10) as r:
            say(f"   free HTTP {r.status} body={r.read().decode()[:80]!r}")
    except urllib.error.HTTPError as e:
        say(f"   free HTTP {e.code} body={e.read().decode()[:80]!r}")
    t0 = time.monotonic()
    dropped = False
    while time.monotonic() - t0 < 30:
        _s, stats = get("/system_stats")
        used = (stats["devices"][0]["vram_total"]
                - stats["devices"][0]["vram_free"]) / 2**30
        if used0 - used > 2.0:
            say(f"   release: {used0:.2f} -> {used:.2f} GiB "
                f"in {time.monotonic() - t0:.1f}s")
            dropped = True
            break
        time.sleep(1)
    if not dropped:
        say(f"   release: no >2 GiB drop in 30s (was {used0:.2f} GiB)")

    # 5. restart round-trip
    say("5. restart()")
    result = comfy_exec.restart(HUB.set_comfy_pending, HUB.set_comfy_start_log)
    say(f"   restart feedback: {result}")
    wait_for(comfy_up, 45, "   comfy back up")

    # 6. stop (success) — leaves the machine as found
    say("6. stop()")
    result = comfy_exec.stop()
    say(f"   stop feedback: {result}")
    wait_for(lambda: not comfy_up(), 10, "   port closed")

    # 7. failed start into a held port + unverified refusal
    say("7. scratch http.server holds :8188; start() must fail with a captured log")
    scratch = subprocess.Popen(
        ["/usr/bin/python3", "-m", "http.server", "8188", "--bind", "127.0.0.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, start_new_session=True)
    time.sleep(1)
    comfy_exec.start(HUB.set_comfy_pending, HUB.set_comfy_start_log)
    wait_for(lambda: SNAP[0] is not None
             and SNAP[0].comfy.start_log is not None, 45,
             "   start_log in snapshot after timeout")
    say(f"   stop() against the scratch holder:")
    result = comfy_exec.stop()
    say(f"   envelope feedback: {result}")
    if result is not None:
        HUB.set_comfy_note(result[1])
    if scratch.poll() is None:
        say("   scratch server left ALIVE (refusal honored)")
    scratch.terminate()
    scratch.wait()
    # the note clears on the next running flip; start_log clears on a
    # successful start
    say("8. real start after the holder is gone")
    comfy_exec.start(HUB.set_comfy_pending, HUB.set_comfy_start_log)
    wait_for(comfy_up, 45, "   comfy up")
    wait_for(lambda: SNAP[0] is not None and SNAP[0].comfy.start_log is None,
             5, "   start_log cleared by the running server")
    say("9. final stop() — machine back as found")
    result = comfy_exec.stop()
    say(f"   stop feedback: {result}")
    GLib.timeout_add(2500, loop.quit)


HUB.start(on_snap)
loop = GLib.MainLoop()
threading.Thread(target=actor, daemon=True).start()
GLib.timeout_add_seconds(420, loop.quit)  # hard cap
loop.run()
HUB.stop()
print(f"total pushes: {COUNT[0]}")
