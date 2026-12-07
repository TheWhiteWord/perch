"""Swap parser tests — recorded real payloads in, the exact fields the
UI renders out (`task/T03-swap-provider.md`, plan → Test practice).

Fixtures: live captures from the production instance (2026-12-07,
idle and with pocket_tts loaded) plus rows from the verified
transcripts in `docs/llama-swap-api.md` (a broken-model 500 activity
row; the 503-paused error body; audiocpp's own /props 404, which
carries no `src` and must not be attributed to swap).

Run: python3 -m unittest discover -s tests/unit
"""

import json
import unittest
from pathlib import Path

from perch import state
from perch.providers.swap import (
    parse_card,
    parse_error_msg,
    parse_inventory,
    parse_last_error,
    parse_model_status,
    parse_pause,
    parse_running,
    parse_sse_event,
    parse_version,
)

FIX = Path(__file__).parent / "fixtures"


def _fixture(name):
    return json.loads((FIX / name).read_text())


def _sse_lines(name):
    return [
        line
        for line in (FIX / name).read_text().splitlines()
        if line.startswith("data:")
    ]


class SseEnvelopeTests(unittest.TestCase):
    def test_replay_order_and_double_parse(self):
        events = [parse_sse_event(line) for line in _sse_lines("sse-replay-idle.txt")]
        self.assertEqual(
            [kind for kind, _ in events],
            ["modelStatus", "uiConfig", "profileChanged", "pauseChanged", "inflight"],
        )
        status = events[0][1]
        self.assertIsInstance(status, list)  # inner payload is a list of records
        self.assertEqual(len(status), 7)
        self.assertEqual(
            {r["id"]: r["state"] for r in status},
            {mid: "stopped" for mid in (
                "embedding", "glm46v-vision", "pocket_tts", "qwen-27B-IQ4",
                "qwen-27B-Q2", "qwen3_asr", "qwen3_tts")},
        )
        self.assertFalse(parse_pause(events[3][1]))

    def test_loaded_replay_marks_ready(self):
        events = [parse_sse_event(line) for line in _sse_lines("sse-replay-loaded.txt")]
        states = parse_model_status(events[0][1])
        self.assertIs(states["pocket_tts"], state.ModelLoadState.LOADED)
        self.assertEqual(
            sum(s is state.ModelLoadState.IDLE for s in states.values()), 6
        )

    def test_non_data_line_ignored(self):
        self.assertIsNone(parse_sse_event("event:message"))


class StateEndpointTests(unittest.TestCase):
    def test_running_states(self):
        self.assertEqual(parse_running(_fixture("running-empty.json")), {})
        loaded = parse_running(_fixture("running-loaded.json"))
        self.assertEqual(
            loaded, {"pocket_tts": state.ModelLoadState.LOADED}
        )
        # "starting" while a child is still loading (ls §3, verified live)
        starting = {"running": [{"model": "qwen-27B-Q2", "state": "starting"}]}
        self.assertIs(
            parse_running(starting)["qwen-27B-Q2"], state.ModelLoadState.STARTING
        )

    def test_inventory_kinds(self):
        kinds = parse_inventory(_fixture("models.json"))
        self.assertEqual(len(kinds), 7)
        self.assertEqual(
            kinds,
            {
                "embedding": state.ModelKind.EMBEDDING,
                "glm46v-vision": state.ModelKind.VISION,
                "pocket_tts": state.ModelKind.TTS,
                "qwen-27B-IQ4": state.ModelKind.CHAT,
                "qwen-27B-Q2": state.ModelKind.CHAT,
                "qwen3_asr": state.ModelKind.ASR,
                "qwen3_tts": state.ModelKind.TTS,
            },
        )

    def test_explicit_kind_is_authoritative(self):
        from perch.providers.swap import _kind

        # config `metadata.kind` wins over every heuristic — an
        # embedding model with full LLM metadata still classifies right
        rec = {"id": "x", "meta": {"llamaswap": {
            "kind": "embedding", "family": "qwen3.8", "quant": "Q4", "type": "model"}}}
        self.assertIs(_kind(rec), state.ModelKind.EMBEDDING)
        # unknown kind values fall through to the heuristics, never crash
        self.assertIs(_kind({"id": "x", "meta": {"llamaswap": {
            "kind": "warp", "family": "qwen3.8"}}}), state.ModelKind.CHAT)
        # and pinning any kind works, not just embedding
        self.assertIs(_kind({"id": "x", "meta": {"llamaswap": {"kind": "asr"}}}),
                      state.ModelKind.ASR)

    def test_legacy_embedding_detection(self):
        # before the config carried an explicit kind, the embedding model
        # was recognizable only by carrying no metadata at all
        from perch.providers.swap import _kind

        rec = {"id": "embedding", "meta": {"llamaswap": {"type": "model"}}}
        self.assertIs(_kind(rec), state.ModelKind.EMBEDDING)

    def test_version(self):
        self.assertEqual(parse_version(_fixture("version.json")), "v279")


class CardTests(unittest.TestCase):
    def test_idle_monitor_is_absent_not_zero(self):
        # no model loaded → nvidia-smi paused → no GPU series → None,
        # rendered as a stale reading, never as "0 GiB used"
        self.assertIsNone(parse_card(_fixture("performance-idle.json"), 16.0))

    def test_gpu_series_read(self):
        used, total, sample_ms = parse_card(_fixture("performance-gpu.json"), None)
        self.assertAlmostEqual(used, 0.49, places=2)
        self.assertAlmostEqual(total, 15.99, places=2)
        # the sample's own wall-clock time — the stale signal is its age
        self.assertGreater(sample_ms, 1_700_000_000_000)
        self.assertLess(sample_ms, 1_800_000_000_000)

    def test_capacity(self):
        from perch.providers.swap import parse_capacity

        self.assertAlmostEqual(parse_capacity({
            "accelerators": [
                {"vendor": "NVIDIA", "model": "NVIDIA GeForce RTX 4070 Ti SUPER",
                 "memory": {"capacity_bytes": 17171480576}}
            ]
        }), 15.99, places=2)


class ErrorSurfaceTests(unittest.TestCase):
    def test_activity_error_row(self):
        # the why of a failed start, from the broken-model transcript
        self.assertEqual(
            parse_last_error(_fixture("activity-error.json")),
            "broken-model: unspecific error: upstream command exited prematurely",
        )

    def test_404_props_passthrough_is_not_a_failure(self):
        # a successful preload 404s in the child's body — the load still
        # happened; the row must not surface as an error
        payload = _fixture("activity-error.json")
        payload = {**payload, "data": payload["data"][:1]}
        self.assertIsNone(parse_last_error(payload))

    def test_paused_refusals_excluded(self):
        # live capture: only "all inference is paused" 503 rows — the
        # paused banner owns that state, the crash line stays hidden
        self.assertIsNone(parse_last_error(_fixture("activity.json")))

    def test_swap_error_attribution(self):
        self.assertEqual(
            parse_error_msg((FIX / "error-503-paused.json").read_text()),
            "all inference is paused",
        )
        # engine errors carry no src — never attributed to swap
        self.assertIsNone(
            parse_error_msg((FIX / "error-child-404.json").read_text())
        )
        self.assertIsNone(parse_error_msg("not json at all"))
        self.assertIsNone(parse_error_msg('{"error": {"message": "x"}}'))


class SnapshotAssemblyTests(unittest.TestCase):
    def test_replay_builds_the_rendered_fields(self):
        """The boundary constructs exactly what the UI renders from a
        fresh SSE connect: kinds + states + not-paused + reachable."""
        events = [parse_sse_event(line) for line in _sse_lines("sse-replay-idle.txt")]
        kinds = parse_inventory(_fixture("models.json"))
        states_ = parse_model_status(events[0][1])
        paused = parse_pause(events[3][1])
        models = tuple(
            state.ModelInfo(id=mid, kind=kinds[mid], state=states_[mid])
            for mid in kinds
        )
        snap = state.SwapSnapshot(
            reachable=True, paused=paused, models=models,
            version=parse_version(_fixture("version.json")),
            last_error=None, pending=None,
        )
        self.assertFalse(snap.paused)
        self.assertTrue(all(m.state is state.ModelLoadState.IDLE for m in models))
        self.assertEqual(len(snap.models), 7)
        self.assertEqual(snap.version, "v279")


if __name__ == "__main__":
    unittest.main()
