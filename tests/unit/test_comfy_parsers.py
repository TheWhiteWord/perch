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
    parse_job_checkpoint,
    parse_job_output,
    parse_job_record,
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
        current, started, records = parse_jobs(_fixture("comfy-jobs-idle.json"))
        self.assertEqual((current, started, records), (None, None, ()))

    def test_in_progress_is_current(self):
        current, started, records = parse_jobs(
            _fixture("comfy-jobs-running.json"))
        self.assertEqual(current, "e05d9c77-cea5-4b76-828e-15364c0a042a")
        self.assertEqual(records, ())  # first-ever job: nothing terminal yet
        # create_time is the elapsed timer source (epoch ms)
        self.assertEqual(started, 1796674829811)

    def test_completed_list_newest_is_last(self):
        # seven completed jobs, newest-first in the payload — the
        # parser must not rely on that order
        payload = _fixture("comfy-jobs-list.json")
        current, _started, records = parse_jobs(payload)
        self.assertIsNone(current)
        # seven completed rows, newest first — create_time decides
        newest = max(payload["jobs"], key=lambda j: j["create_time"])
        self.assertEqual(records[0].id, newest["id"])
        reversed_ = {"jobs": list(reversed(payload["jobs"]))}
        self.assertEqual(parse_jobs(reversed_)[2][0].id, records[0].id)

    def test_current_and_last_coexist(self):
        # a render in flight over a completed history: the in_progress
        # row is the cancel target, the newest other row the last job
        in_progress = _fixture("comfy-jobs-running.json")["jobs"][0]
        completed = _fixture("comfy-jobs-list.json")["jobs"]
        current, _started, records = parse_jobs({"jobs": completed + [in_progress]})
        self.assertEqual(current, in_progress["id"])
        self.assertEqual(records[0].id, completed[0]["id"])


class JobOutcomeTests(unittest.TestCase):
    """Terminal outcomes (live captures 2026-12-08 — a failed OOM
    render, a mid-sampler cancel, a queued-then-dequeued pending job)."""

    def test_pending_is_never_a_record(self):
        # the pending row is the newest in the list while a render
        # holds the queue — it has not run and is no one's record
        by_status = {j["status"]: j["id"] for j in
                     _fixture("comfy-jobs-mixed.json")["jobs"]}
        current, _started, records = parse_jobs(_fixture("comfy-jobs-mixed.json"))
        self.assertEqual(current, by_status["in_progress"])
        self.assertEqual(records[0].id, by_status["failed"])
        self.assertNotIn(by_status["pending"], [r.id for r in records])

    def test_failed_record_carries_the_exception_and_duration(self):
        # the newest terminal row failed mid-run: one-line OOM message
        # (raw is multi-line with CUDA tips), run duration from the
        # row's execution times, fraction 0.0 until enriched with what
        # the observer saw
        row = next(j for j in _fixture("comfy-jobs-mixed.json")["jobs"]
                   if j["status"] == "failed")
        rec = parse_job_record(row)
        self.assertEqual(rec.status, "failed")
        self.assertEqual(rec.fraction, 0.0)
        self.assertIn("KSampler: ", rec.error)
        self.assertNotIn("\n", rec.error)
        self.assertIn("out of memory", rec.error)
        self.assertIsNotNone(rec.duration_s)

    def test_cancelled_record_has_no_exception(self):
        # a cancel is not an error: the cancelled row carries the
        # status, duration, and nothing else
        row = next(j for j in _fixture("comfy-jobs-cancelled.json")["jobs"]
                   if j["status"] == "cancelled")
        rec = parse_job_record(row)
        self.assertEqual(rec.status, "cancelled")
        self.assertIsNone(rec.error)
        self.assertEqual(rec.fraction, 0.0)
        self.assertIsNotNone(rec.duration_s)

    def test_completed_record_is_full_by_definition(self):
        # completed = sampling done — the bar is honestly 1.0 even
        # when the observer never saw a step of it
        row = next(j for j in _fixture("comfy-jobs-cancelled.json")["jobs"]
                   if j["status"] == "completed")
        rec = parse_job_record(row)
        self.assertEqual(rec.status, "completed")
        self.assertEqual(rec.fraction, 1.0)
        self.assertIsNone(rec.error)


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


class OutputImageTests(unittest.TestCase):
    """The completed record's saved image — the icon's click target
    (live-verified shape 2026-12-09: node → images[{filename,
    subfolder, type}], type "output" for a durable render)."""

    def test_first_saved_output_image(self):
        self.assertEqual(
            parse_job_output(_fixture("comfy-job-detail.json")),
            ("perch_t05_00001_.png", "", "output"),
        )

    def test_temp_artifacts_are_not_renders(self):
        # a preview/temp image is addressed to the submitter and
        # vanishes — it is not the record's object
        self.assertIsNone(parse_job_output(
            {"outputs": {"9": {"images": [
                {"filename": "p.png", "subfolder": "", "type": "temp"}]}}}))
        self.assertIsNone(parse_job_output(
            {"outputs": {"9": {"images": [{"filename": "", "subfolder": "",
                                           "type": "output"}]}}}))

    def test_no_outputs_names_nothing(self):
        # a failed run or a workflow that saved nothing: no icon
        self.assertIsNone(parse_job_output({}))
        self.assertIsNone(parse_job_output({"outputs": {}}))
        self.assertIsNone(parse_job_output(None))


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
                records=(state.JobRecord(
                    id="cf89a1d7", status="completed", fraction=1.0,
                    steps=(20, 20), duration_s=5,
                    model=parse_job_checkpoint(_fixture("comfy-job-detail.json")),
                    error=None),),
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
        self.assertEqual(snap.records[0].model,
                         "SDXL/JuggernautXL.safetensors")
        # the card: device-wide, always fresh while the server runs
        self.assertFalse(reading.card.stale)
        self.assertAlmostEqual(reading.card.used_gib, 7.24, places=1)

    def test_stopped_reading_carries_no_card(self):
        reading = ComfyReading(
            comfy=state.ComfySnapshot(
                running=False, version=None, job_id=None,
                job_started_ms=None, queue_depth=0,
                records=(state.JobRecord(  # survives a stop
                    id="cf89a1d7", status="completed", fraction=1.0,
                    steps=None, duration_s=5,
                    model="SDXL/JuggernautXL.safetensors", error=None),),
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
    """The observer pump: per-prompt observed storage, the running-job
    gate, and the record enrichment — the parts that make both bars
    honest."""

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
        self.assertAlmostEqual(p._observed[pid].fraction, 0.5)

    def test_steps_come_from_progress_events(self):
        pid = "55a78704-ac01-4f48-93e4-89b50f7548c6"
        p = self._provider(_running=True, _job_id=pid)
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress.json")))
        self.assertEqual((p._observed[pid].steps_done,
                          p._observed[pid].steps_total), (2, 4))
        # both events land within one step; the pair composes
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress-state-mid.json")))
        self.assertAlmostEqual(p._observed[pid].fraction, 0.5)
        self.assertEqual(p._observed[pid].steps_done, 2)

    def test_record_freezes_at_the_last_observed_state(self):
        # the live view ends, the record keeps the frozen bar: the
        # enrichment reads the same per-prompt store the live gate
        # reads — an unobserved ending honestly stays 0.0
        pid = "55a78704-ac01-4f48-93e4-89b50f7548c6"
        p = self._provider()
        # hermetic: the detail fetch is live HTTP — seed the cache the
        # enrichment reads so no server is needed (a cancelled row has
        # no output, so nothing else leaves the machine either)
        p._details = {pid: (None, None, None)}
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress.json")))
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress-state-mid.json")))
        row = next(j for j in _fixture("comfy-jobs-mixed.json")["jobs"]
                   if j["status"] == "failed")
        from perch.providers.comfy import parse_job_record
        cancelled_row = dict(row)
        cancelled_row["id"] = pid
        cancelled_row["status"] = "cancelled"
        rec = p._enrich((parse_job_record(cancelled_row),))[0]
        self.assertAlmostEqual(rec.fraction, 0.5)
        self.assertEqual(rec.steps, (2, 4))

    def test_foreign_prompt_never_renders(self):
        # events for another prompt (stale render, foreign submission)
        # never surface for the running job
        p = self._provider(_running=True, _job_id="running-job")
        p._on_ws_text(json.dumps(_fixture("comfy-ws-progress.json")))
        self.assertNotIn("running-job", p._observed)

    def test_bad_event_is_ignored(self):
        p = self._provider(_running=True, _job_id="running-job")
        p._on_ws_text("not json")
        p._on_ws_text(json.dumps({"type": "progress", "data": {}}))
        self.assertEqual(p._observed, {})


class BatchTests(unittest.TestCase):
    """The queue box's truth: live rows in, drain-ordered dots out —
    finished members keep their dot until the batch empties."""

    def _provider(self, **fields):
        from perch.providers.comfy import ComfyProvider
        p = ComfyProvider()
        for name, value in fields.items():
            setattr(p, name, value)
        return p

    def test_live_rows_oldest_submission_first(self):
        from perch.providers.comfy import parse_live_jobs
        payload = _fixture("comfy-jobs-mixed.json")
        dots = parse_live_jobs(payload)
        self.assertEqual([d.status for d in dots], ["running", "pending"])
        self.assertEqual(len({d.id for d in dots}), 2)
        # submission order, not list order: the earlier create_time runs
        self.assertEqual(
            [job["id"] for job in sorted(payload["jobs"],
                                         key=lambda j: j["create_time"])
             if job["status"] in ("in_progress", "pending")],
            [d.id for d in dots])

    def test_batch_members_settle_and_drain(self):
        from perch.providers.comfy import parse_live_jobs
        p = self._provider()
        live = parse_live_jobs(_fixture("comfy-jobs-mixed.json"))
        first, second = live  # submission order
        self.assertEqual([d.status for d in live], ["running", "pending"])
        # the queue forms: the running job, everything queued behind it
        batch = p._update_batch(live, ())
        self.assertEqual([(d.id, d.status) for d in batch],
                         [(first.id, "running"), (second.id, "pending")])
        # the first finished green — its dot keeps its place, settled;
        # the second is on the sampler now, the ring moved to it
        done = state.JobRecord(
            id=first.id, status="completed", fraction=1.0,
            steps=None, duration_s=42, model=None, error=None)
        done2 = state.JobRecord(
            id=second.id, status="completed", fraction=1.0,
            steps=None, duration_s=7, model=None, error=None)
        p._batch = batch
        batch = p._update_batch(
            (state.JobDot(second.id, "running"),), (done,))
        self.assertEqual([(d.id, d.status) for d in batch],
                         [(first.id, "completed"), (second.id, "running")])
        # drain: nothing live left — the all-settled row lingers as
        # the batch's summary, then the box disappears for good
        p._batch = batch
        drained = p._update_batch((), (done, done2))
        self.assertEqual([(d.id, d.status) for d in drained],
                         [(first.id, "completed"),
                          (second.id, "completed")])
        # the linger expires: the box goes, the bars stay grey
        p._batch = drained
        p._drained_at -= 10
        self.assertEqual(p._update_batch((), (done, done2)), ())
        self.assertIsNone(p._drained_at)
