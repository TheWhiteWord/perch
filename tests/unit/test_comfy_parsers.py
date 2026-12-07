"""ComfyUI parser tests — recorded real payloads in, the exact fields
the UI renders out (`task/T05-comfy-provider.md`, plan → Test practice).

Fixtures: live captures from the production instance (2026-12-07) —
idle and SDXL-resident `/system_stats`, `/queue` idle / mid-render /
with a pending entry, `/api/jobs` idle / in_progress / seven completed
(newest first), and a completed job's detail carrying the workflow the
checkpoint name is parsed from (`docs/comfyui-api.md` → the survey
that established every shape).

Run: python3 -m unittest discover -s tests/unit
"""

import json
import unittest
from pathlib import Path

from perch import state
from perch.providers.comfy import (
    ComfyReading,
    parse_job_checkpoint,
    parse_jobs,
    parse_queue_depth,
    parse_system_stats,
)

FIX = Path(__file__).parent / "fixtures"


def _fixture(name):
    return json.loads((FIX / name).read_text())


class SystemStatsTests(unittest.TestCase):
    def test_idle_reading(self):
        version, used, total = parse_system_stats(_fixture("comfy-system-stats-idle.json"))
        self.assertEqual(version, "0.34.2")
        self.assertAlmostEqual(total, 15.56, places=1)
        self.assertLess(used, 1.0)  # nothing resident

    def test_loaded_reading_is_vram_not_torch_pool(self):
        # SDXL resident: used ≈ 7.2 GiB. The torch pool (torch_vram_free
        # ≈ 13.6 MB even loaded — cudaMallocAsync red herring) is never
        # read; only the device delta moves when a checkpoint loads.
        _version, used, total = parse_system_stats(
            _fixture("comfy-system-stats-loaded.json")
        )
        self.assertAlmostEqual(used, 7.24, places=1)
        self.assertAlmostEqual(total, 15.56, places=1)


class QueueTests(unittest.TestCase):
    def test_depths(self):
        self.assertEqual(parse_queue_depth(_fixture("comfy-queue-idle.json")), 0)
        # a single job executing: nothing pending — dots are the
        # *pending* depth, so an only-running render shows no dots
        self.assertEqual(parse_queue_depth(_fixture("comfy-queue-running.json")), 0)
        self.assertEqual(parse_queue_depth(_fixture("comfy-queue-pending.json")), 1)

    def test_running_entry_carries_prompt_id(self):
        # the entry shape: [priority, prompt_id, <graph>, {…}, […]] —
        # perch only ever counts; the graph stays discarded at the
        # boundary
        entry = _fixture("comfy-queue-running.json")["queue_running"][0]
        self.assertEqual(entry[1], "e05d9c77-cea5-4b76-828e-15364c0a042a")


class JobsTests(unittest.TestCase):
    def test_idle(self):
        self.assertEqual(parse_jobs(_fixture("comfy-jobs-idle.json")), (None, None))

    def test_in_progress_is_current(self):
        current, last = parse_jobs(_fixture("comfy-jobs-running.json"))
        self.assertEqual(current, "e05d9c77-cea5-4b76-828e-15364c0a042a")
        self.assertIsNone(last)  # first-ever job: nothing finished yet

    def test_completed_list_newest_is_last(self):
        # seven completed jobs, newest-first in the payload — the
        # parser must not rely on that order
        payload = _fixture("comfy-jobs-list.json")
        current, last = parse_jobs(payload)
        self.assertIsNone(current)
        self.assertEqual(last, max(payload["jobs"], key=lambda j: j["create_time"])["id"])
        reversed_ = {"jobs": list(reversed(payload["jobs"]))}
        self.assertEqual(parse_jobs(reversed_)[1], last)

    def test_current_and_last_coexist(self):
        # a render in flight over a completed history: the in_progress
        # row is the cancel target, the newest other row the last job
        in_progress = _fixture("comfy-jobs-running.json")["jobs"][0]
        completed = _fixture("comfy-jobs-list.json")["jobs"]
        current, last = parse_jobs({"jobs": completed + [in_progress]})
        self.assertEqual(current, in_progress["id"])
        self.assertEqual(last, completed[0]["id"])


class CheckpointTests(unittest.TestCase):
    def test_requested_checkpoint_from_workflow(self):
        # the only durable home of "which checkpoint" — inside the
        # recorded workflow (requested, never residency)
        self.assertEqual(
            parse_job_checkpoint(_fixture("comfy-job-detail.json")),
            "SDXL/JuggernautXL.safetensors",
        )

    def test_no_loader_names_nothing(self):
        self.assertIsNone(parse_job_checkpoint({"workflow": {"prompt": {}}}))
        self.assertIsNone(parse_job_checkpoint({}))


class SnapshotAssemblyTests(unittest.TestCase):
    def test_reading_builds_the_rendered_fields(self):
        version, used, total = parse_system_stats(
            _fixture("comfy-system-stats-loaded.json")
        )
        reading = ComfyReading(
            comfy=state.ComfySnapshot(
                running=True,
                version=version,
                job_id=None,
                queue_depth=parse_queue_depth(_fixture("comfy-queue-idle.json")),
                last_job=parse_job_checkpoint(_fixture("comfy-job-detail.json")),
                last_error=None,
                start_log=None,
                pending=None,
            ),
            card=state.CardReading(used, total, 0.0, stale=False),
        )
        snap = reading.comfy
        self.assertTrue(snap.running)
        self.assertEqual(snap.version, "0.34.2")
        self.assertIsNone(snap.job_id)
        self.assertEqual(snap.last_job, "SDXL/JuggernautXL.safetensors")
        # the card: device-wide, always fresh while the server runs
        self.assertFalse(reading.card.stale)
        self.assertAlmostEqual(reading.card.used_gib, 7.24, places=1)

    def test_stopped_reading_carries_no_card(self):
        reading = ComfyReading(
            comfy=state.ComfySnapshot(
                running=False, version=None, job_id=None, queue_depth=0,
                last_job="SDXL/JuggernautXL.safetensors",  # survives a stop
                last_error=None, start_log=None, pending=None,
            ),
            card=None,
        )
        self.assertFalse(reading.comfy.running)
        self.assertIsNone(reading.card)


if __name__ == "__main__":
    unittest.main()
