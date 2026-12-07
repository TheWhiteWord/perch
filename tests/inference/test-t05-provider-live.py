"""T05 live acceptance harness (headless): runs the real ProviderHub
against the live services and prints snapshot changes, with scheduled
comfy stop/start transitions."""
import subprocess
import threading
from gi.repository import GLib

from perch.provider_hub import ProviderHub

hub = ProviderHub()
last = [None]
count = [0]


def on_snap(snap):
    count[0] += 1
    key = (
        round(snap.card.used_gib, 2), snap.card.stale,
        snap.swap.reachable, snap.swap.version,
        snap.comfy.running, snap.comfy.version, snap.comfy.job_id,
        snap.comfy.queue_depth, snap.comfy.last_job, snap.comfy.last_error,
    )
    if key != last[0]:
        last[0] = key
        print(f"[{count[0]:3d}] card={snap.card.used_gib:.2f}/{snap.card.total_gib:.2f}"
              f" stale={snap.card.stale}"
              f" | swap rc={snap.swap.reachable} v={snap.swap.version}"
              f" | comfy run={snap.comfy.running} v={snap.comfy.version}"
              f" job={snap.comfy.job_id} q={snap.comfy.queue_depth}"
              f" last={snap.comfy.last_job} err={snap.comfy.last_error}",
              flush=True)


def stop_comfy():
    subprocess.run(
        ["/home/davide/.local/share/comfy-mcp/bin/comfy", "stop", "--port", "8188"],
        env={"VIRTUAL_ENV": "/home/davide/.local/share/comfy-mcp",
             "PATH": "/usr/bin:/bin:/usr/local/bin"},
        capture_output=True, text=True, timeout=30)
    print("--- comfy stop issued", flush=True)


def start_comfy():
    subprocess.Popen(
        ["/home/davide/.local/bin/comfyui"],
        stdout=open("/tmp/perch-t05/comfyui-restart.log", "ab"),
        stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        start_new_session=True)
    print("--- comfy start issued", flush=True)


hub.start(on_snap)
loop = GLib.MainLoop()
GLib.timeout_add(6000, lambda: (threading.Thread(target=stop_comfy).start(), False)[1])
GLib.timeout_add(26000, lambda: (threading.Thread(target=start_comfy).start(), False)[1])
GLib.timeout_add_seconds(45, loop.quit)
loop.run()
hub.stop()
print(f"total pushes: {count[0]}")
