"""Unit tests for structured_decode_grammar_profiler."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from structured_decode_grammar_profiler import (
    GrammarProfileError,
    GrammarSpec,
    profile_grammar,
)
from structured_decode_grammar_profiler.cli import main


class TestStructuredDecodeGrammarProfiler(unittest.TestCase):
    def test_detects_dead_end_and_unreachable_states(self) -> None:
        spec = GrammarSpec(
            start_state="S0",
            accept_states=("ACC",),
            transitions={
                "S0": {"a": "ACC", "b": "TRAP"},
                "TRAP": {"c": "TRAP"},
                "ORPHAN": {"a": "ACC"},
            },
        )
        rep = profile_grammar(spec, ["a", "b", "c", "x"])
        self.assertEqual(rep.dead_end_states, ("TRAP",))
        self.assertEqual(rep.unreachable_states, ("ORPHAN",))

    def test_jump_forward_ratio_computed_accurately(self) -> None:
        spec = GrammarSpec(
            start_state="S0",
            accept_states=("END",),
            transitions={
                "S0": {"{": "S1"},
                "S1": {":": "S2"},
                "S2": {"1": "END", "2": "END"},
            },
        )
        rep = profile_grammar(spec, ["{", ":", "1", "2"])
        self.assertEqual(set(rep.jump_forward_states), {"S0", "S1"})
        self.assertAlmostEqual(rep.jump_forward_ratio, 2 / 3, places=3)

    def test_branching_factor_and_mask_latency_positive(self) -> None:
        spec = GrammarSpec(
            start_state="S0",
            accept_states=("END",),
            transitions={"S0": {"a": "END", "b": "END", "c": "END"}},
        )
        rep = profile_grammar(spec, ["a", "b", "c", "d", "e"], mask_iterations=50)
        self.assertEqual(rep.avg_branching_factor, 3.0)
        self.assertAlmostEqual(rep.avg_vocab_coverage, 0.6, places=3)
        self.assertGreaterEqual(rep.avg_mask_build_us, 0.0)

    def test_empty_vocab_or_accept_states_raises(self) -> None:
        with self.assertRaises(GrammarProfileError):
            profile_grammar(GrammarSpec("S0", (), {"S0": {"a": "S0"}}), ["a"])
        with self.assertRaises(GrammarProfileError):
            profile_grammar(GrammarSpec("S0", ("S0",), {}), [])

    def test_cyclic_accepting_grammar_has_no_dead_ends(self) -> None:
        spec = GrammarSpec(
            start_state="ARR",
            accept_states=("DONE",),
            transitions={
                "ARR": {"[": "ITEM"},
                "ITEM": {"x": "SEP", "]": "DONE"},
                "SEP": {",": "ITEM", "]": "DONE"},
            },
        )
        rep = profile_grammar(spec, ["[", "]", ",", "x"])
        self.assertEqual(rep.dead_end_states, ())
        self.assertEqual(rep.unreachable_states, ())

    def test_cli_demo(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--demo", "--json"]), 0)
        out = json.loads(buf.getvalue())
        self.assertIn("DEAD_SINK", out["dead_end_states"])

    def test_cli_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "grammar.json"
            p.write_text(
                json.dumps({
                    "start_state": "A",
                    "accept_states": ["B"],
                    "transitions": {"A": {"ok": "B"}},
                    "vocab": ["ok", "bad"],
                }),
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                self.assertEqual(main(["--input", str(p), "--json"]), 0)
            self.assertEqual(json.loads(buf2.getvalue())["dead_end_states"], [])


if __name__ == "__main__":
    unittest.main()
