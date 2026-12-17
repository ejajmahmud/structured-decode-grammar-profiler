"""CLI entrypoint for structured-decode-grammar-profiler."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from .core import GrammarProfileError, GrammarSpec, profile_grammar


def _demo_payload() -> dict:
    return {
        "start_state": "START",
        "accept_states": ["END"],
        "transitions": {
            "START": {"{": "KEY_STATUS"},
            "KEY_STATUS": {'"status"': "COLON_1"},
            "COLON_1": {":": "VAL_STATUS"},
            "VAL_STATUS": {'"ok"': "COMMA", '"err"': "COMMA", '"pending"': "DEAD_SINK"},
            "COMMA": {",": "KEY_CODE", "}": "END"},
            "KEY_CODE": {'"code"': "COLON_2"},
            "COLON_2": {":": "VAL_CODE"},
            "VAL_CODE": {"200": "CLOSE", "400": "CLOSE", "500": "CLOSE"},
            "CLOSE": {"}": "END"},
            "DEAD_SINK": {},
        },
        "vocab": ["{", "}", ",", ":", '"status"', '"code"', '"ok"', '"err"', '"pending"', "200", "400", "500", "other"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="structured-decode-grammar-profiler",
        description="Profile constrained JSON/CFG grammars for dead-end states, jump-forward ratios, and mask latency.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in JSON-FSM demo.")
    parser.add_argument("--input", type=str, help="Path to JSON file with grammar transitions and vocab.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args(argv)

    if not args.demo and not args.input:
        parser.error("Provide --demo or --input <path>.")

    payload = json.loads(Path(args.input).read_text(encoding="utf-8")) if args.input else _demo_payload()
    try:
        spec = GrammarSpec(
            start_state=payload["start_state"],
            accept_states=tuple(payload["accept_states"]),
            transitions=payload["transitions"],
        )
        rep = profile_grammar(spec, payload["vocab"])
    except (GrammarProfileError, KeyError, TypeError) as exc:
        print(f"Grammar profile error: {exc}")
        return 2

    if args.as_json:
        print(json.dumps(asdict(rep), indent=2))
    else:
        print(
            f"States={rep.total_states} | Dead-ends={list(rep.dead_end_states)} "
            f"| Jump-Forward={rep.jump_forward_ratio:.1%} | AvgBranch={rep.avg_branching_factor:.2f} "
            f"| AvgMask={rep.avg_mask_build_us:.2f}us"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
