#!/usr/bin/env python3
"""Compute honest per-engine Brier/reliability reports after the outcome gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import ENGINE_LABELS, load_config, read_feedback
from flywheel import stage_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--audit", default="")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    config = load_config(args.config)
    feedback = read_feedback(config["feedback_path"])
    gate = stage_report(config, feedback)
    output = Path(args.output) if args.output else Path("outputs") / str(config["date"]) / "calibration_report.json"
    report: dict = {"gate": gate, "status": "INSUFFICIENT_DATA", "engines": {}}
    if gate["real_visited_outcomes"] >= gate["calibration_minimum_real_outcomes"]:
        audit_path = Path(args.audit) if args.audit else Path("outputs") / str(config["date"]) / "audit_candidates.csv"
        audit = pd.read_csv(audit_path)
        real = feedback[
            feedback["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
            & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
            & feedback["visited"].astype(str).str.casefold().isin({"true", "1", "yes"})
        ].copy()
        joined = real.merge(audit, on="osm_id", how="inner", suffixes=("_feedback", "_audit"))
        target = joined["lead_created"].astype(str).str.casefold().isin({"true", "1", "yes"}).astype(float)
        report["joined_real_outcomes"] = int(len(joined))
        if len(joined) >= gate["calibration_minimum_real_outcomes"]:
            report["status"] = "MEASURED"
            for engine in ENGINE_LABELS:
                probability = pd.to_numeric(joined[f"probability_{engine}"], errors="coerce").fillna(0.0).clip(0, 1)
                bins = pd.cut(probability, bins=np.linspace(0, 1, 11), include_lowest=True)
                reliability = [
                    {"bin": str(label), "n": int(len(group)), "mean_probability": float(group["p"].mean()), "observed_rate": float(group["y"].mean())}
                    for label, group in pd.DataFrame({"p": probability, "y": target, "bin": bins}).groupby("bin", observed=False)
                    if len(group)
                ]
                report["engines"][engine] = {"brier_score": float(np.mean((probability - target) ** 2)), "reliability": reliability}
        else:
            report["status"] = "INSUFFICIENT_JOINED_HISTORY"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
