"""ComfyUI parser tests — recorded real payloads in, the exact fields
the UI renders out (`task/T05-comfy-provider.md`, plan → Test practice).

Fixtures: live captures from the production instance (2026-12-07) —
idle and SDXL-resident `/system_stats`, `/queue` idle / mid-render /
with a pending entry, `/api/jobs` idle / in_progress / seven completed
(newest first), and a completed job's detail carrying the workflow the
checkpoint name is parsed from (`docs/comfyui-api.md` → the survey
that established every shape). `/ws` progress events: live captures
from the 2026-12-08 observer run — a client_id-less submission
broadcasts `progress` and `progress_state` to every socket (the
comfy-mcp case perch actually renders).

Run: python3 -m unittest discover -s tests/unit
"""

import json
import unittest
from pathlib import Path

from perch import state
from perch.providers.comfy import (
    ComfyReading,
    LastJob,
    parse_job_checkpoint,
    parse_jobs,
    parse_progress,
    parse_progress_state,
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
        self.assertEqual(parse_jobs(_fixture("comfy-jobs-idle.json")),
                         (None, None, None))

    def test_in_progress_is_current(self):
        current, started, last = parse_jobs(_fixture("comfy-jobs-running.json"))
        self.assertEqual(current, "e05d9c77-cea5-4b76-828e-15364c0a042a")
        self.assertIsNone(last)  # first-ever job: nothing finished yet
        # create_time is the elapsed timer source (epoch ms)
        self.assertEqual(started, 1796674829811)

    def test_completed_list_newest_is_last(self):
        # seven completed jobs, newest-first in the payload — the
        # parser must not rely on that order
        payload = _fixture("comfy-jobs-list.json")
        current, _started, last = parse_jobs(payload)
        self.assertIsNone(current)
        newest = max(payload["jobs"], key=lambda j: j["create_time"])
        self.assertEqual((last.id, last.status), (newest["id"], newest["status"]))
        reversed_ = {"jobs": list(reversed(payload["jobs"]))}
        self.assertEqual(parse_jobs(reversed_)[2].id, last.id)

    def test_current_and_last_coexist(self):
        # a render in flight over a completed history: the in_progress
        # row is the cancel target, the newest other row the last job
        in_progress = _fixture("comfy-jobs-running.json")["jobs"][0]
        completed = _fixture("comfy-jobs-list.json")["jobs"]
        current, _started, last = parse_jobs({"jobs": completed + [in_progress]})
        self.assertEqual(current, in_progress["id"])
        self.assertEqual(last.id, completed[0]["id"])


class JobOutcomeTests(unittest.TestCase):
    """Terminal outcomes (live captures 2026-12-08 — a failed OOM
    render, a mid-sampler cancel, a queued-then-dequeued pending job)."""

    def test_pending_is_never_the_last_job(self):
        # the pending row is the newest in the list while a render
        # holds the queue — it has not run and must not wear the label
        by_status = {j["status"]: j["id"] for j in
                     _fixture("comfy-jobs-mixed.json")["jobs"]}
        current, _started, last = parse_jobs(_fixture("comfy-jobs-mixed.json"))
        self.assertEqual(current, by_status["in_progress"])
        self.assertEqual(last.id, by_status["failed"])
        self.assertNotEqual(last.id, by_status["pending"])

    def test_failed_row_carries_the_exception(self):
        _current, _started, last = parse_jobs(_fixture("comfy-jobs-mixed.json"))
        self.assertEqual(last.status, "failed")
        self.assertEqual(last.node, "KSampler")
        # the message is collapsed to one line — the raw OOM text is
        # multi-line with CUDA tips
        self.assertNotIn("\n", last.error)
        self.assertIn("out of memory", last.error)

    def test_cancelled_row_has_no_exception(self):
        # a cancel is not an error: the newest terminal row (the
        # mid-sampler cancel, newer than the completed render before
        # it) carries the status and nothing else
        current, _started, last = parse_jobs(
            _fixture("comfy-jobs-cancelled.json"))
        self.assertIsNone(current)
        self.assertEqual(last.status, "cancelled")
        self.assertIsNone(last.node)
        self.assertIsNone(last.error)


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
                job_started_ms=None,
                queue_depth=parse_queue_depth(_fixture("comfy-queue-idle.json")),
                last_job=parse_job_checkpoint(_fixture("comfy-job-detail.json")),
                last_status="completed",
                last_fail=None,
                last_error=None,
                start_log=None,
                pending=None,
                progress=None,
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
                running=False, version=None, job_id=None,
                job_started_ms=None, queue_depth=0,
                last_job="SDXL/JuggernautXL.safetensors",  # survives a stop
                last_status="completed", last_fail=None,  # so does the outcome
                last_error=None, start_log=None, pending=None,
                progress=None,
            ),
            card=None,
        )
        self.assertFalse(reading.comfy.running)
        self.assertIsNone(reading.card)


if __name__ == "__main__":
    unittest.main()


class ProgressEventTests(unittest.TestCase):
    """The /ws events an observer socket receives for a client_id-less
    submission (live 2026-12-08, `docs/comfyui-api.md` → Progress)."""

    def test_progress_is_the_current_nodes_steps(self):
        pid, value, max_ = parse_progress(
            _fixture("comfy-ws-progress.json")["data"])
        self.assertEqual((pid, value, max_),
                         ("55a78704-ac01-4f48-93e4-89b50f7548c6", 2, 4))

    def test_progress_state_is_sampling_work(self):
        # mid-sampler: the KSampler at 2 of 4 — the finished loaders
        # around it are trivial nodes (max 1.0) and weigh nothing; a
        # node-count denominator would read low on cached re-renders
        _pid, fraction = parse_progress_state(
            _fixture("comfy-ws-progress-state-mid.json")["data"])
        self.assertAlmostEqual(fraction, 0.5)

    def test_progress_state_end_is_sampling_done(self):
        # the sampler finished at 4 of 4 — decode/save may still run
        _pid, fraction = parse_progress_state(
            _fixture("comfy-ws-progress-state-end.json")["data"])
        self.assertAlmostEqual(fraction, 1.0)


class ProviderProgressTests(unittest.TestCase):
    """The observer pump: prompt-keyed storage and the running-job
    gate — the parts that make the bar honest."""

    def _provider(self, **fields):
        from perch.providers.comfy import ComfyProvider
        p = ComfyProvider()
        for name, value in fields.items():
            setattr(p, name, value)
        return p

    def test_fraction_comes_from_the_event(self):
        pid = "55a78704-ac01-4f48-93e4-89b50f7548c6"
        p = self._provider(_running=True, _job_id=pid)
        event = json.dumps(_fixture("comfy-ws-progress-state-mid.json"))
        p._on_ws_text(event)
        # sampling work only: 2 of 4 steps, whatever else executed
        self.assertAlmostEqual(p._progress.fraction, 0.5)

    def test_steps_come_from_progress_events(self):
        pid = "55a78704-ac01-4f48-93e4-89b50f7548c6"
        p = self._provider(_running=True, _job_id=pid)
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress.json")))
        self.assertEqual((p._progress.steps_done, p._progress.steps_total),
                         (2, 4))
        # both events land within one step; the pair composes
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress-state-mid.json")))
        self.assertAlmostEqual(p._progress.fraction, 0.5)
        self.assertEqual(p._progress.steps_done, 2)

    def test_foreign_prompt_never_overwrites(self):
        # events for another prompt (stale render, foreign submission)
        # store nothing that would render for the running job
        p = self._provider(_running=True, _job_id="running-job")
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress.json")))
        self.assertNotEqual(p._progress_pid, "running-job")

    def test_bad_event_is_ignored(self):
        p = self._provider(_running=True, _job_id="running-job")
        p._on_ws_text("not json")
        p._on_ws_text(json.dumps({"type": "progress", "data": {}}))
        self.assertIsNone(p._progress)
