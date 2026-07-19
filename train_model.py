#!/usr/bin/env python3
"""Gate and, only when eligible, train a leakage-controlled logistic challenger."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from engine import load_config, read_feedback
from flywheel import stage_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--history-features", type=Path, default=Path("data/model_feature_history.csv"))
    parser.add_argument("--output", type=Path, default=Path("outputs/model_challenger_report.json"))
    args = parser.parse_args()
    config = load_config(args.config)
    feedback = read_feedback(config["feedback_path"])
    gate = stage_report(config, feedback)
    report = {"gate": gate, "status": "INSUFFICIENT_DATA", "model_written": False}
    if gate["stage"] == "SUPERVISED_ELIGIBLE" and args.history_features.exists():
        frame = pd.read_csv(args.history_features)
        features = sorted(column for column in frame.columns if column.startswith("feature_"))
        required = {"recorded_at", "lead_created", "evidence_status", "quarantined", *features}
        missing = sorted(required.difference(frame.columns))
        if missing or not features:
            raise RuntimeError(f"model history missing fields/features: {missing}")
        frame = frame[
            frame["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
            & ~frame["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
        ].sort_values("recorded_at")
        cut = int(len(frame) * (1.0 - float(config["flywheel"]["time_test_fraction"])))
        train, test = frame.iloc[:cut], frame.iloc[cut:]
        if len(train) < gate["supervised_minimum_real_outcomes"] or test["lead_created"].nunique() < 2:
            report["status"] = "INSUFFICIENT_TIME_SPLIT_CLASS_COVERAGE"
        else:
            model = LogisticRegression(max_iter=1000, random_state=int(config["seed"]))
            model.fit(train[features], train["lead_created"].astype(int))
            probability = model.predict_proba(test[features])[:, 1]
            report.update(
                {
                    "status": "CHALLENGER_EVALUATED_NOT_PROMOTED",
                    "model": "logistic_regression",
                    "train_rows": len(train),
                    "test_rows": len(test),
                    "test_brier": brier_score_loss(test["lead_created"].astype(int), probability),
                    "test_roc_auc": roc_auc_score(test["lead_created"].astype(int), probability),
                    "features": features,
                    "model_written": False,
                    "note": "Promotion requires comparison to incumbent reliability and decision utility; this command never auto-promotes.",
                }
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
