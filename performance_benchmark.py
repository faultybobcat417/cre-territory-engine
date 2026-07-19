#!/usr/bin/env python3
"""Benchmark a scoring-only engine run and write a machine-readable receipt."""

from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

from engine import execute_engine


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config_v5.yaml")
    parser.add_argument("--limit-seconds", type=float, default=300.0)
    parser.add_argument("--output", type=Path, default=Path("receipts/performance_v5.json"))
    args = parser.parse_args()

    started = time.perf_counter()
    result = execute_engine(args.config, write_outputs=False)
    elapsed = time.perf_counter() - started
    receipt = {
        "config": args.config,
        "elapsed_seconds": round(elapsed, 3),
        "limit_seconds": args.limit_seconds,
        "passed": elapsed <= args.limit_seconds,
        "python": platform.python_version(),
        "scored_candidate_rows": int(result.manifest["operations"]["full_candidate_universe_rows"]),
        "route_rows": int(len(result.recommendations)),
        "scope": "scoring-only; excludes workbook and map rendering",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
