#!/usr/bin/env python3
"""Record field feedback and audit any guarded category×engine prior update."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from engine import (
    ENGINE_LABELS,
    FEEDBACK_COLUMNS,
    EngineError,
    feedback_prior_adjustments,
    load_config,
    read_feedback,
)


TRUE_VALUES = {"true", "1", "yes", "y"}
FALSE_VALUES = {"false", "0", "no", "n"}
OUTCOME_BOOLEAN_FIELDS = [
    "visited",
    "decision_maker_reached",
    "conversation_completed",
    "follow_up_required",
    "appointment_booked",
    "lead_created",
]


def parse_boolean(value: str, field: str) -> str:
    normalized = str(value).strip().lower()
    if normalized in TRUE_VALUES:
        return "true"
    if normalized in FALSE_VALUES:
        return "false"
    raise EngineError(f"{field} must be true or false")


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def ask_choice(prompt: str, choices: list[str], default: str) -> str:
    while True:
        value = ask(f"{prompt} ({'/'.join(choices)})", default).lower()
        if value in choices:
            return value
        print(f"Enter one of: {', '.join(choices)}")


def choose_recommendation(audit: pd.DataFrame) -> pd.Series:
    print("Today's route:")
    for _, row in audit.sort_values("route_position").iterrows():
        print(f"  {int(row['route_position'])}. {row['name']} [{row['osm_id']}]")
    while True:
        raw = ask("Route position")
        try:
            position = int(raw)
        except ValueError:
            print("Enter a route position from 1 to 10.")
            continue
        match = audit[audit["route_position"] == position]
        if len(match) == 1:
            return match.iloc[0]
        print("Enter a route position from 1 to 10.")


def resolve_recommendation(audit: pd.DataFrame, args: argparse.Namespace) -> pd.Series:
    if args.osm_id:
        match = audit[audit["osm_id"].astype(str) == str(args.osm_id)]
    elif args.business:
        match = audit[audit["name"].astype(str).str.casefold() == str(args.business).casefold()]
    else:
        return choose_recommendation(audit)
    if len(match) != 1:
        raise EngineError("business selector must match exactly one recommendation in today's audit file")
    return match.iloc[0]


def build_record(config: dict[str, Any], recommendation: pd.Series, args: argparse.Namespace) -> dict[str, str]:
    interactive = not (args.osm_id or args.business)

    def value(name: str, prompt: str, default: str = "") -> str:
        current = getattr(args, name)
        return ask(prompt, default) if interactive and current is None else str(current if current is not None else default)

    boolean_fields = {
        "visited": "Visited",
        "decision_maker_reached": "Decision-maker reached",
        "conversation_completed": "Conversation completed",
        "follow_up_required": "Follow-up required",
        "appointment_booked": "Appointment booked",
        "lead_created": "Lead created",
        "incorrect_recommendation": "Incorrect recommendation",
    }
    booleans: dict[str, str] = {}
    for field, label in boolean_fields.items():
        raw = value(field, label, "false")
        booleans[field] = parse_boolean(raw, field)

    if interactive:
        interest = ask_choice("Interest level", ["none", "low", "medium", "high"], "none")
        discovered = ask_choice(
            "Opportunity type discovered",
            ["buyer", "seller", "investor", "leasing_landlord", "leasing_tenant", "none"],
            "none",
        )
        evidence_status = ask_choice("Evidence status", ["field_observed", "simulated_demo"], "field_observed").upper()
    else:
        interest = str(args.interest_level or "none").lower()
        discovered = str(args.opportunity_type_discovered or "none").lower()
        evidence_status = str(args.evidence_status or "FIELD_OBSERVED").upper()
    if interest not in {"none", "low", "medium", "high"}:
        raise EngineError("interest_level must be none, low, medium, or high")
    if discovered not in set(ENGINE_LABELS) | {"none"}:
        raise EngineError("opportunity_type_discovered is not recognized")
    if evidence_status not in {"FIELD_OBSERVED", "SIMULATED_DEMO"}:
        raise EngineError("evidence_status must be FIELD_OBSERVED or SIMULATED_DEMO")

    recorded_at = args.recorded_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {
        "recorded_at": recorded_at,
        "run_date": str(config["date"]),
        "representative": str(config["representative"]),
        "osm_id": str(recommendation["osm_id"]),
        "business_name": str(recommendation["name"]),
        "category": str(recommendation["category"]),
        "recommended_engine": str(recommendation["recommended_engine"]),
        **booleans,
        "interest_level": interest,
        "opportunity_type_discovered": discovered,
        "outcome": value("outcome", "Quick outcome", ""),
        "follow_up_due": value("follow_up_due", "Follow-up due (YYYY-MM-DD)", ""),
        "lease_expiry_date": value("lease_expiry_date", "Lease expiry (YYYY-MM-DD, if field-verified)", ""),
        "checkin_lat": value("checkin_lat", "Check-in latitude", ""),
        "checkin_lon": value("checkin_lon", "Check-in longitude", ""),
        "checkin_at": value("checkin_at", "Check-in timestamp", ""),
        "failure_reason": value("failure_reason", "Failure reason", ""),
        "notes": value("notes", "Representative notes", ""),
        "manager_review": "not_required",
        "quarantined": "false",
        "anomaly_reason": "",
        "evidence_status": evidence_status,
    }
    return {column: record.get(column, "") for column in FEEDBACK_COLUMNS}


def current_prior(
    config: dict[str, Any], feedback: pd.DataFrame, category: str, engine: str
) -> tuple[float, int]:
    adjustment = feedback_prior_adjustments(config, feedback).get((category, engine))
    if adjustment:
        return float(adjustment["adjusted"]), int(adjustment["n"])
    base = float(config["category_priors"][category][engine])
    accepted_status = {
        str(value).upper() for value in config["feedback_learning"]["accepted_evidence_status"]
    }
    visited = feedback[
        feedback["visited"].astype(str).str.lower().isin(TRUE_VALUES)
        & feedback["category"].eq(category)
        & feedback["recommended_engine"].eq(engine)
        & feedback["evidence_status"].astype(str).str.upper().isin(accepted_status)
    ]
    return base, int(len(visited))


def quarantine_reasons(
    config: dict[str, Any], before: pd.DataFrame, record: dict[str, str]
) -> list[str]:
    guard = config["feedback_learning"]["anomaly_guard"]
    reasons: list[str] = []
    timestamp = pd.to_datetime(record.get("recorded_at"), utc=True, errors="coerce")
    if pd.isna(timestamp):
        reasons.append("invalid_recorded_at")
    else:
        maximum = datetime.now(timezone.utc) + timedelta(
            minutes=float(guard["maximum_future_minutes"])
        )
        if timestamp.to_pydatetime() > maximum:
            reasons.append("future_recorded_at")
        if timestamp.year < 2000:
            reasons.append("implausibly_old_recorded_at")
        prior_times = pd.to_datetime(
            before.loc[
                before["representative"].astype(str).eq(str(record.get("representative", "")))
                & before["osm_id"].astype(str).eq(str(record.get("osm_id", ""))),
                "recorded_at",
            ],
            utc=True,
            errors="coerce",
        ).dropna()
        threshold = float(guard["rapid_duplicate_minutes"])
        if any(abs((timestamp - value).total_seconds()) / 60.0 <= threshold for value in prior_times):
            reasons.append("rapid_repeat_location_feedback")
    true_count = sum(
        str(record.get(field, "")).strip().lower() in TRUE_VALUES
        for field in OUTCOME_BOOLEAN_FIELDS
    )
    if true_count >= int(guard["all_true_outcome_count"]):
        reasons.append("all_true_outcome_pattern")
    checkin_lat, checkin_lon = record.get("checkin_lat", ""), record.get("checkin_lon", "")
    if bool(checkin_lat) != bool(checkin_lon):
        reasons.append("partial_checkin_coordinates")
    if checkin_lat and checkin_lon:
        try:
            lat, lon = float(checkin_lat), float(checkin_lon)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                reasons.append("invalid_checkin_coordinates")
        except ValueError:
            reasons.append("invalid_checkin_coordinates")
    return sorted(set(reasons))


def append_feedback(
    config: dict[str, Any],
    record: dict[str, str],
    additional_anomalies: list[str] | None = None,
) -> dict[str, Any]:
    feedback_path = Path(config["feedback_path"])
    feedback_path.parent.mkdir(parents=True, exist_ok=True)
    before = read_feedback(feedback_path)
    duplicate = before[
        before["recorded_at"].astype(str).eq(record["recorded_at"])
        & before["representative"].astype(str).eq(record["representative"])
        & before["osm_id"].astype(str).eq(record["osm_id"])
    ]
    if not duplicate.empty:
        raise EngineError("an identical representative/location/timestamp feedback record already exists")
    record = {column: str(record.get(column, "")) for column in FEEDBACK_COLUMNS}
    anomalies = sorted(
        set(quarantine_reasons(config, before, record) + list(additional_anomalies or []))
    )
    if anomalies:
        record["quarantined"] = "true"
        record["manager_review"] = "required"
        record["anomaly_reason"] = "|".join(anomalies)
        record["evidence_status"] = "QUARANTINED"
    else:
        record["quarantined"] = "false"
        record["manager_review"] = record["manager_review"] or "not_required"
    old_prior, old_n = current_prior(config, before, record["category"], record["recommended_engine"])
    needs_header = not feedback_path.exists() or feedback_path.stat().st_size == 0
    with feedback_path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FEEDBACK_COLUMNS)
        if needs_header:
            writer.writeheader()
        writer.writerow(record)
    after = read_feedback(feedback_path)
    new_prior, new_n = current_prior(config, after, record["category"], record["recommended_engine"])
    update = {
        "timestamp": record["recorded_at"],
        "category": record["category"],
        "engine": record["recommended_engine"],
        "osm_id": record["osm_id"],
        "old_prior": round(old_prior, 8),
        "new_prior": round(new_prior, 8),
        "old_eligible_sample_count": old_n,
        "new_eligible_sample_count": new_n,
        "minimum_samples": int(config["feedback_learning"]["minimum_samples"]),
        "prior_changed": abs(new_prior - old_prior) > 1e-12,
        "evidence_status": record["evidence_status"],
        "quarantined": record["quarantined"],
        "manager_review": record["manager_review"],
        "anomaly_reason": record["anomaly_reason"],
    }
    update_path = Path(config["update_log_path"])
    update_path.parent.mkdir(parents=True, exist_ok=True)
    with update_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(update, sort_keys=True) + "\n")
    return update


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--config", default="config.yaml")
    result.add_argument("--business")
    result.add_argument("--osm-id")
    for field in (
        "visited",
        "decision-maker-reached",
        "conversation-completed",
        "follow-up-required",
        "appointment-booked",
        "lead-created",
        "incorrect-recommendation",
    ):
        result.add_argument(f"--{field}", dest=field.replace("-", "_"))
    result.add_argument("--interest-level")
    result.add_argument("--opportunity-type-discovered")
    result.add_argument("--failure-reason")
    result.add_argument("--notes")
    result.add_argument("--outcome")
    result.add_argument("--follow-up-due")
    result.add_argument("--lease-expiry-date")
    result.add_argument("--checkin-lat")
    result.add_argument("--checkin-lon")
    result.add_argument("--checkin-at")
    result.add_argument("--evidence-status")
    result.add_argument("--recorded-at")
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        config = load_config(args.config)
        audit_path = Path("outputs") / str(config["date"]) / "audit_candidates.csv"
        if not audit_path.exists():
            raise EngineError(f"daily audit file not found: {audit_path}; run run.py first")
        audit = pd.read_csv(audit_path)
        recommendation = resolve_recommendation(audit, args)
        record = build_record(config, recommendation, args)
        update = append_feedback(config, record)
    except (EngineError, OSError, ValueError) as exc:
        print(f"FEEDBACK FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"feedback_recorded={record['business_name']} [{record['osm_id']}]")
    print(
        f"guarded_prior={update['old_prior']:.8f}->{update['new_prior']:.8f} "
        f"eligible_n={update['old_eligible_sample_count']}->{update['new_eligible_sample_count']} "
        f"changed={str(update['prior_changed']).lower()} "
        f"quarantined={update['quarantined']} review={update['manager_review']}"
    )
    print(f"update_log={config['update_log_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
