#!/usr/bin/env python3
"""Report the only model stage allowed by the measured outcome volume."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from engine import load_config, read_feedback


def stage_report(config: dict, feedback) -> dict:
    real = feedback[
        feedback["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
        & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
        & feedback["visited"].astype(str).str.casefold().isin({"true", "1", "yes"})
    ]
    n = int(len(real))
    calibrated_min = int(config["flywheel"]["calibration_minimum_real_outcomes"])
    supervised_min = int(config["flywheel"]["supervised_minimum_real_outcomes"])
    if n >= supervised_min:
        stage = "SUPERVISED_ELIGIBLE"
    elif n >= calibrated_min:
        stage = "CALIBRATED_PRIORS_ELIGIBLE"
    else:
        stage = "PRIORS_ONLY"
    return {
        "stage": stage,
        "real_visited_outcomes": n,
        "calibration_minimum_real_outcomes": calibrated_min,
        "supervised_minimum_real_outcomes": supervised_min,
        "training_target": config["flywheel"]["training_target"],
        "simulated_rows_excluded": int(feedback["evidence_status"].astype(str).str.upper().eq("SIMULATED_DEMO").sum()),
        "quarantined_rows_excluded": int(feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"}).sum()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    config = load_config(args.config)
    report = stage_report(config, read_feedback(config["feedback_path"]))
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
