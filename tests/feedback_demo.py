"""Run feedback.py against temporary SIMULATED_DEMO logs and show the guarded update."""

from __future__ import annotations

import csv
import subprocess
import tempfile
from pathlib import Path
import sys

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import FEEDBACK_COLUMNS, execute_engine, load_config


audit = pd.read_csv("outputs/2026-07-18/audit_candidates.csv")
target = audit[audit["category"].eq("industrial/warehouse")].iloc[0]
with tempfile.TemporaryDirectory() as temp:
    temp_path = Path(temp)
    config = load_config("config.yaml")
    config["feedback_path"] = str(temp_path / "feedback.csv")
    config["update_log_path"] = str(temp_path / "updates.jsonl")
    config["feedback_learning"]["visited_cooldown_days"] = 0
    config["feedback_learning"]["accepted_evidence_status"] = ["FIELD_OBSERVED", "SIMULATED_DEMO"]
    config_path = temp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    with Path(config["feedback_path"]).open("w", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=FEEDBACK_COLUMNS).writeheader()
    final_output = ""
    for number in range(1, 4):
        command = [
            ".venv/bin/python",
            "feedback.py",
            "--config",
            str(config_path),
            "--osm-id",
            str(target["osm_id"]),
            "--visited",
            "true",
            "--decision-maker-reached",
            "true",
            "--conversation-completed",
            "true",
            "--interest-level",
            "high",
            "--opportunity-type-discovered",
            str(target["recommended_engine"]),
            "--follow-up-required",
            "true",
            "--appointment-booked",
            "true",
            "--lead-created",
            "true",
            "--incorrect-recommendation",
            "false",
            "--evidence-status",
            "SIMULATED_DEMO",
            "--recorded-at",
            f"2026-01-0{number}T12:00:00+00:00",
            "--notes",
            "Temporary guarded-feedback demonstration",
        ]
        final_output = subprocess.run(command, check=True, text=True, capture_output=True).stdout.strip()
        print(f"feedback_entry_{number}")
        print(final_output)
    assert "changed=true" in final_output
    future = execute_engine(config_path, write_outputs=False)
    future_target = future.internal_recommendations[
        future.internal_recommendations["osm_id"].astype(str).eq(str(target["osm_id"]))
    ]
    assert len(future_target) == 1
    old_score = float(target["priority_score"])
    new_score = float(future_target.iloc[0]["priority_score"])
    assert new_score != old_score
    print(f"future_priority_score={old_score:.8f}->{new_score:.8f}")
print("feedback_demo_verified=true; default feedback log was not changed")
