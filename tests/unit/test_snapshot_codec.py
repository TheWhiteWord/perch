"""The snapshot JSON codec — the demo's zero-drift guarantee.

`to_json`/`from_json` walk the state dataclasses generically, so the
tests here are the proof the format cannot drift: every mock state
round-trips to an equal snapshot, absent keys fall back to the
dataclasses' own defaults (an old file survives a new field), and a
bad value raises a `ValueError` naming the field — the demo loader
keeps its last good state on exactly that signal."""

import os
import tempfile
import unittest
from unittest import mock

from perch import provider_mock, snapshot_codec, state

_STATES = ("normal", "preloading", "down", "paused", "crash", "render",
           "comfy-starting", "comfy-start-failed", "comfy-failed",
           "comfy-batch")


class RoundTrip(unittest.TestCase):
    """Every mock state → JSON → an equal snapshot: the whole contract
    (enums, tuples, nested dataclasses, None fields) survives."""

    def test_every_mock_state_round_trips(self):
        for name in _STATES:
            with self.subTest(name):
                snap = provider_mock._state(name)
                self.assertEqual(snapshot_codec.from_json(
                    snapshot_codec.to_json(snap)), snap)

    def test_absent_keys_keep_their_defaults(self):
        """An old or hand-trimmed file: fields with defaults may be
        omitted — the dataclass answers, the codec adds nothing."""
        snap = snapshot_codec.from_json(
            '{"card": {"used_gib": 1, "total_gib": 2, "read_at": 3,'
            ' "stale": false},'
            ' "swap": {"reachable": true, "paused": false, "models": [],'
            ' "version": null, "last_error": null, "pending": null},'
            ' "comfy": {"running": true, "version": "0.34.2",'
            ' "job_id": "j1", "job_started_ms": 5, "queue_depth": 0,'
            ' "records": [], "last_error": null, "start_log": null,'
            ' "pending": null, "progress": null}}')
        self.assertEqual(snap.comfy.batch, ())  # the defaulted field
        self.assertEqual(snap.swap.models, ())

    def test_record_defaults(self):
        rec = snapshot_codec.from_json(
            '{"card": {"used_gib": 1, "total_gib": 2, "read_at": 3,'
            ' "stale": false},'
            ' "swap": {"reachable": true, "paused": false, "models": [],'
            ' "version": null, "last_error": null, "pending": null},'
            ' "comfy": {"running": false, "version": null, "job_id": null,'
            ' "job_started_ms": null, "queue_depth": 0,'
            ' "records": [{"id": "j1", "status": "completed",'
            ' "fraction": 1.0, "steps": [8, 8], "duration_s": 4,'
            ' "model": "m.safetensors", "error": null}],'
            ' "last_error": null, "start_log": null, "pending": null,'
            ' "progress": null}}'
        ).comfy.records[0]
        self.assertIsNone(rec.output)  # defaulted
        self.assertIsNone(rec.dims)  # defaulted
        self.assertEqual(rec.steps, (8, 8))  # list → tuple

    def test_bad_value_names_the_field(self):
        with self.assertRaisesRegex(ValueError, "ModelInfo.kind"):
            snapshot_codec.from_json(
                '{"card": {"used_gib": 1, "total_gib": 2, "read_at": 3,'
                ' "stale": false},'
                ' "swap": {"reachable": true, "paused": false,'
                ' "models": [{"id": "m", "kind": "bogus",'
                ' "state": "idle"}], "version": null, "last_error": null,'
                ' "pending": null},'
                ' "comfy": {"running": false, "version": null,'
                ' "job_id": null, "job_started_ms": null, "queue_depth": 0,'
                ' "records": [], "last_error": null, "start_log": null,'
                ' "pending": null, "progress": null}}')

    def test_unknown_key_is_ignored(self):
        """The live app of tomorrow writes a field today's codec does
        not know: the demo still loads — the codec never rejects
        forward additions."""
        snap = snapshot_codec.from_json(
            '{"card": {"used_gib": 1, "total_gib": 2, "read_at": 3,'
            ' "stale": false, "from_the_future": 7},'
            ' "swap": {"reachable": true, "paused": false, "models": [],'
            ' "version": null, "last_error": null, "pending": null},'
            ' "comfy": {"running": false, "version": null, "job_id": null,'
            ' "job_started_ms": null, "queue_depth": 0, "records": [],'
            ' "last_error": null, "start_log": null, "pending": null,'
            ' "progress": null}}')
        self.assertFalse(snap.comfy.running)

    def test_dump_write_is_atomic(self):
        snap = provider_mock._state("normal")
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "nested", "capture.json")
            snapshot_codec.write_atomic(path, snap)
            self.assertEqual(snapshot_codec.from_json(
                open(path, encoding="utf-8").read()), snap)
            self.assertEqual(os.listdir(os.path.dirname(path)),
                             ["capture.json"])  # no .part left behind


class DemoFileState(unittest.TestCase):
    """The mock's PERCH_MOCK_FILE mode: the demo's live-editing source."""

    def test_file_mode_reads_and_follows_edits(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "state.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(snapshot_codec.to_json(
                    provider_mock._state("normal")))
            with mock.patch.dict(os.environ, {"PERCH_MOCK_FILE": path}):
                p = provider_mock.MockProvider()
                seen = []
                p.start(seen.append)
                self.assertTrue(seen[0].swap.reachable)

                # an edit is the next state — save the file, the panel
                # follows on the next read
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(snapshot_codec.to_json(
                        provider_mock._state("comfy-failed")))
                edited = p._current()
                self.assertEqual(edited, snapshot_codec.from_json(
                    snapshot_codec.to_json(edited)))
                self.assertIsNotNone(edited.comfy.records)

                # a half-edited save keeps the last good state
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write('{"comfy": {"records": '
                             '[{"status": "nonsense"}]}}')
                self.assertEqual(p._current(), edited)

    def test_missing_file_keeps_last_good(self):
        with mock.patch.dict(os.environ,
                             {"PERCH_MOCK_FILE": "/nonexistent/state.json"}):
            p = provider_mock.MockProvider()
            seen = []
            p.start(seen.append)
            self.assertTrue(seen[0].swap.reachable)  # the fallback state
            # and it stays: every read rebuilds the same fallback
            # (fresh card timestamps aside, the state never breaks)
            again = p._current()
            self.assertEqual(again.swap, seen[0].swap)
            self.assertEqual(again.comfy, seen[0].comfy)


if __name__ == "__main__":
    unittest.main()
