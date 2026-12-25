"""CLI entry point for the /v1/research public-data conformance harness."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .lanes import LANES, compare_lane_receipts, evaluate_lane
from .ledger_harness import run_sdk_conformance_demo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", choices=tuple(LANES.keys()), help="Evaluate one synthetic conformance lane")
    parser.add_argument("--candidate", choices=("reference", "negative-control"), default="reference")
    parser.add_argument("--max-cases", type=int)
    parser.add_argument("--out", type=Path, help="Optional path to write local fixture receipt JSON")
    parser.add_argument("--verify-all", action="store_true", help="Run all 4 lanes + WAL/readback conformance checks")
    args = parser.parse_args(argv)

    if args.verify_all:
        summary: dict[str, object] = {"lanes": {}}
        for lane in LANES:
            ref = evaluate_lane(lane, "reference")
            neg = evaluate_lane(lane, "negative-control")
            delta = compare_lane_receipts(ref, neg)
            summary["lanes"][lane] = {  # type: ignore[index]
                "status": ref["evidence"]["status"],
                "fixture_sha256": ref["evidence"]["fixture_sha256"],
                "negative_vs_reference_delta": delta,
            }
        with tempfile.TemporaryDirectory() as tmp:
            summary["ledger_demo"] = run_sdk_conformance_demo(tmp)
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0

    lane = args.lane or "world-model-v1"
    receipt = evaluate_lane(lane, args.candidate, max_cases=args.max_cases)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{lane} ({args.candidate}) -> {receipt['evidence']['status']}: {receipt['evidence']['metrics']}")
    return 0 if receipt["evidence"]["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
