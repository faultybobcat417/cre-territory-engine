#!/usr/bin/env python3
"""Correlate audited signal contributions with field-observed lead outcomes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from engine import load_config, read_feedback


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--audit", default="")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    config = load_config(args.config)
    feedback = read_feedback(config["feedback_path"])
    real = feedback[
        feedback["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
        & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
        & feedback["visited"].astype(str).str.casefold().isin({"true", "1", "yes"})
    ].copy()
    audit_path = Path(args.audit) if args.audit else Path("outputs") / str(config["date"]) / "audit_candidates.csv"
    audit = pd.read_csv(audit_path) if audit_path.exists() else pd.DataFrame()
    joined = real.merge(audit, on="osm_id", how="inner", suffixes=("_feedback", "_audit")) if not audit.empty else pd.DataFrame()
    report = {"status": "INSUFFICIENT_DATA", "real_joined_outcomes": int(len(joined)), "training_target": "lead_created", "attribution": []}
    if len(joined) >= 20:
        target = joined["lead_created"].astype(str).str.casefold().isin({"true", "1", "yes"}).astype(float)
        rows = []
        for column in sorted(value for value in joined.columns if value.startswith("contribution_")):
            values = pd.to_numeric(joined[column], errors="coerce")
            correlation = values.corr(target) if values.nunique(dropna=True) > 1 and target.nunique() > 1 else float("nan")
            rows.append({"signal_family": column.removeprefix("contribution_"), "pearson_correlation_with_lead": None if pd.isna(correlation) else float(correlation), "n": int(values.notna().sum())})
        report.update({"status": "MEASURED_ASSOCIATION_NOT_CAUSAL", "attribution": rows})
    output = Path(args.output) if args.output else Path("outputs") / str(config["date"]) / "attribution_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
