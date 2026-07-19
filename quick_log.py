#!/usr/bin/env python3
"""Quickly record a field outcome for one stop on today's generated route."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from engine import FEEDBACK_COLUMNS, EngineError, load_config
from feedback import append_feedback


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route_position", type=int, choices=range(1, 11))
    parser.add_argument(
        "outcome", choices=["completed", "not_home", "missed_visit", "follow_up", "declined"]
    )
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--notes", default="")
    parser.add_argument("--checkin-lat", default="")
    parser.add_argument("--checkin-lon", default="")
    parser.add_argument("--checkin-at", default="")
    parser.add_argument("--evidence-status", default="FIELD_OBSERVED")
    args = parser.parse_args()
    config = load_config(args.config)
    audit_path = Path("outputs") / str(config["date"]) / "audit_candidates.csv"
    if not audit_path.exists():
        raise EngineError(f"run the engine first; missing {audit_path}")
    audit = pd.read_csv(audit_path, keep_default_na=False)
    match = audit[audit["route_position"].astype(int).eq(args.route_position)]
    if len(match) != 1:
        raise EngineError("route position did not resolve to exactly one current recommendation")
    target = match.iloc[0]
    follow_up = args.outcome in {"not_home", "missed_visit", "follow_up"}
    due = date.fromisoformat(str(config["date"])) + timedelta(
        days=int(config["day_planning"]["follow_up_days"])
    )
    record = {column: "" for column in FEEDBACK_COLUMNS}
    record.update(
        {
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_date": str(config["date"]),
            "representative": str(config["representative"]),
            "osm_id": str(target["osm_id"]),
            "business_name": str(target["name"]),
            "category": str(target["category"]),
            "recommended_engine": str(target["recommended_engine"]),
            "visited": "true",
            "decision_maker_reached": "true" if args.outcome == "completed" else "false",
            "conversation_completed": "true" if args.outcome == "completed" else "false",
            "interest_level": "none",
            "opportunity_type_discovered": "none",
            "follow_up_required": str(follow_up).lower(),
            "appointment_booked": "false",
            "lead_created": "false",
            "incorrect_recommendation": "false",
            "outcome": args.outcome,
            "follow_up_due": due.isoformat() if follow_up else "",
            "checkin_lat": args.checkin_lat,
            "checkin_lon": args.checkin_lon,
            "checkin_at": args.checkin_at,
            "failure_reason": "not home" if args.outcome == "not_home" else "",
            "notes": args.notes,
            "manager_review": "not_required",
            "quarantined": "false",
            "evidence_status": args.evidence_status,
        }
    )
    update = append_feedback(config, record)
    print(
        f"quick_log_saved={target['osm_id']} outcome={args.outcome} "
        f"quarantined={update['quarantined']} follow_up_due={record['follow_up_due'] or 'none'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
