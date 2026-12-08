"""Comfy stop-envelope parser tests — recorded envelopes in, the exact
typed feedback the panel renders out (`task/T06-comfy-executor.md`,
plan → Test practice).

Fixtures: a live successful stop of the survey's setsid-spawned,
untracked instance (2026-12-07) and the refusal envelopes from the
verified transcripts in `docs/comfyui-api.md` → Stop (quiet port, a
scratch non-ComfyUI server, dry-run).

Run: python3 -m unittest discover -s tests/unit
"""

import unittest
from pathlib import Path

from perch.executors.comfy import parse_stop_envelope

FIX = Path(__file__).parent / "fixtures"


class StopEnvelopeTests(unittest.TestCase):
    def test_successful_stop_is_not_an_error(self):
        self.assertIsNone(
            parse_stop_envelope((FIX / "comfy-stop-ok.json").read_text())
        )

    def test_dry_run_is_not_an_error(self):
        # verified, untracked, nothing stopped — still a successful call
        self.assertIsNone(
            parse_stop_envelope((FIX / "comfy-stop-dry-run.json").read_text())
        )

    def test_quiet_port_is_typed_feedback(self):
        self.assertEqual(
            parse_stop_envelope(
                (FIX / "comfy-stop-port-not-listening.json").read_text()
            ),
            ("port_not_listening", "Nothing is listening on port 8188."),
        )

    def test_refused_kill_is_typed_feedback(self):
        # a non-ComfyUI holder on the port: refused and left alive —
        # the code is what `restart` keys on to skip the start
        code, message = parse_stop_envelope(
            (FIX / "comfy-stop-unverified-process.json").read_text()
        )
        self.assertEqual(code, "unverified_process")
        self.assertIn("Refusing to stop pid 7896", message)


if __name__ == "__main__":
    unittest.main()


class ActiveJobIdsTests(unittest.TestCase):
    """Cancel-all's target list: the running row plus the pending ones
    (`/api/jobs` truth, live-verified statuses)."""

    def test_running_and_pending_are_cancel_targets(self):
        import json
        payload = json.loads((FIX / "comfy-jobs-mixed.json").read_text())
        by_status = {j["status"]: j["id"] for j in payload["jobs"]}
        from perch.executors.comfy import active_job_ids
        self.assertEqual(set(active_job_ids(payload)),
                         {by_status["in_progress"], by_status["pending"]})

    def test_terminal_rows_are_not_cancelled(self):
        # completed/failed/cancelled rows are history — cancel-all
        # touches only what can still be stopped
        from perch.executors.comfy import active_job_ids
        self.assertEqual(active_job_ids({"jobs": [
            {"id": "a", "status": "completed"},
            {"id": "b", "status": "failed"},
        ]}), ())
        self.assertEqual(active_job_ids({}), ())
