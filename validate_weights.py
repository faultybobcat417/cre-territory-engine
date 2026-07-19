#!/usr/bin/env python3
"""Champion/challenger governance gate; never promotes on insufficient data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from engine import load_config, read_feedback
from flywheel import stage_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--incumbent", type=Path, default=Path("weights/20260719.yaml"))
    parser.add_argument("--challenger", type=Path, default=Path("weights/20260719.yaml"))
    parser.add_argument("--output", type=Path, default=Path("receipts/weight_validation.json"))
    args = parser.parse_args()
    config = load_config(args.config)
    gate = stage_report(config, read_feedback(config["feedback_path"]))
    incumbent = yaml.safe_load(args.incumbent.read_text(encoding="utf-8"))
    challenger = yaml.safe_load(args.challenger.read_text(encoding="utf-8"))
    identical = incumbent["scoring_families"] == challenger["scoring_families"] and incumbent["engine_family_weights"] == challenger["engine_family_weights"]
    report = {
        "incumbent": str(args.incumbent),
        "challenger": str(args.challenger),
        "gate": gate,
        "weights_identical": identical,
        "decision": "CHAMPION_RETAINED_IDENTICAL" if identical else "NO_PROMOTION_INSUFFICIENT_FIELD_OUTCOMES" if gate["stage"] == "PRIORS_ONLY" else "REQUIRES_TIME_SPLIT_EVALUATION",
        "promotion_executed": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
