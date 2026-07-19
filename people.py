"""Rep assignment, collision protection, and manager rollups."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import yaml

from engine import haversine_km


@dataclass(frozen=True)
class RepProfile:
    name: str
    zone: str
    home_lat: float
    home_lon: float
    workday_start: str
    workday_end: str


def load_reps(path: str) -> tuple[list[RepProfile], dict[str, Any]]:
    from pathlib import Path

    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    profiles = [
        RepProfile(
            name=str(record["name"]),
            zone=str(record["zone"]),
            home_lat=float(record["home_base"]["lat"]),
            home_lon=float(record["home_base"]["lon"]),
            workday_start=str(record["workday"]["start"]),
            workday_end=str(record["workday"]["end"]),
        )
        for record in payload["representatives"]
    ]
    if len({profile.name for profile in profiles}) != len(profiles):
        raise ValueError("rep profile names must be unique")
    return profiles, payload


def assign_territories(
    candidates: pd.DataFrame,
    profiles: list[RepProfile],
    *,
    region: str,
    per_rep: int = 25,
) -> pd.DataFrame:
    if not profiles:
        raise ValueError("at least one rep profile is required")
    score_column = "ranking_score" if "ranking_score" in candidates else "priority_score"
    pool = candidates.sort_values([score_column, "osm_id"], ascending=[False, True]).head(per_rep * len(profiles)).copy()
    if len(pool) < len(profiles):
        raise ValueError("not enough candidates for rep assignment")
    loads = {profile.name: 0 for profile in profiles}
    values = {profile.name: 0.0 for profile in profiles}
    assignments = []
    for _, row in pool.iterrows():
        eligible = [profile for profile in profiles if loads[profile.name] < per_rep]
        chosen = min(
            eligible,
            key=lambda profile: (
                loads[profile.name],
                values[profile.name]
                + 0.05 * float(haversine_km(profile.home_lat, profile.home_lon, row["lat"], row["lon"])),
                profile.name,
            ),
        )
        record = row.to_dict()
        record.update(
            {
                "region": region,
                "zone": chosen.zone,
                "territory": f"{chosen.zone}-{str(row['municipality']).replace(' ', '_')}",
                "cluster": int(row.get("territory_cluster", 0)),
                "territory_representative": chosen.name,
                "home_distance_km": round(float(haversine_km(chosen.home_lat, chosen.home_lon, row["lat"], row["lon"])), 4),
            }
        )
        assignments.append(record)
        loads[chosen.name] += 1
        values[chosen.name] += float(row[score_column])
    result = pd.DataFrame(assignments)
    if result["osm_id"].duplicated().any():
        raise AssertionError("rep assignment overlap detected")
    counts = result["territory_representative"].value_counts()
    if int(counts.max() - counts.min()) > 1:
        raise AssertionError("rep assignment load differs by more than one candidate")
    return result.sort_values(["territory_representative", score_column, "osm_id"], ascending=[True, False, True]).reset_index(drop=True)


def collision_candidates(feedback: pd.DataFrame, as_of: str, cooldown_days: int) -> set[str]:
    if feedback.empty:
        return set()
    recorded = pd.to_datetime(feedback["recorded_at"], utc=True, errors="coerce")
    reference = pd.Timestamp(as_of, tz="UTC") + pd.Timedelta(days=1)
    recent = (
        feedback["visited"].astype(str).str.casefold().isin({"true", "1", "yes"})
        & recorded.notna()
        & ((reference - recorded).dt.total_seconds() / 86400.0 <= cooldown_days)
        & ~feedback["outcome"].astype(str).str.casefold().isin({"not_home", "missed_visit"})
    )
    return set(feedback.loc[recent, "osm_id"].astype(str))


def build_rep_daily_routes(assignments: pd.DataFrame, daily_count: int = 10) -> pd.DataFrame:
    """Publish each rep's highest-ranked collision-free daily picks."""
    score_column = "ranking_score" if "ranking_score" in assignments else "priority_score"
    ordered = assignments.sort_values(
        ["territory_representative", score_column, "osm_id"],
        ascending=[True, False, True],
    ).copy()
    routes = ordered.groupby("territory_representative", sort=True, as_index=False).head(daily_count).copy()
    routes["rep_route_position"] = routes.groupby("territory_representative", sort=True).cumcount() + 1
    if routes["osm_id"].duplicated().any():
        raise AssertionError("daily rep route collision detected")
    counts = routes.groupby("territory_representative")["osm_id"].nunique()
    if not counts.eq(daily_count).all():
        raise AssertionError(f"each rep requires exactly {daily_count} daily picks: {counts.to_dict()}")
    columns = [
        "territory_representative", "rep_route_position", "osm_id", "name", "full_address",
        "municipality", "category", "recommended_engine", "priority_score", "risk_adjusted_score",
        "confidence_score", "region", "zone", "territory", "cluster", "home_distance_km",
    ]
    return routes[columns].sort_values(["territory_representative", "rep_route_position"]).reset_index(drop=True)


def manager_rollup(assignments: pd.DataFrame, feedback: pd.DataFrame, assumed_value: float = 100000.0, cycle_days: float = 90.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    review = feedback[
        feedback["manager_review"].astype(str).str.casefold().eq("required")
        | feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
    ].copy()
    truth = {"true", "1", "yes"}
    for representative, group in assignments.groupby("territory_representative", sort=True):
        local = feedback[feedback["representative"].astype(str).eq(str(representative))]
        assigned = int(group["osm_id"].nunique())
        visited = int(local["visited"].astype(str).str.casefold().isin(truth).sum())
        dm = int(local["decision_maker_reached"].astype(str).str.casefold().isin(truth).sum())
        conversations = int(local["conversation_completed"].astype(str).str.casefold().isin(truth).sum())
        appointments = int(local["appointment_booked"].astype(str).str.casefold().isin(truth).sum())
        leads = int(local["lead_created"].astype(str).str.casefold().isin(truth).sum())
        opportunities = max(leads, appointments)
        win_rate = leads / max(conversations, 1)
        velocity = opportunities * assumed_value * win_rate / max(cycle_days, 1.0)
        rows.append(
            {
                "representative": representative,
                "assigned": assigned,
                "visited": visited,
                "decision_maker_reached": dm,
                "conversations": conversations,
                "appointments": appointments,
                "leads": leads,
                "assumed_opportunity_value_cad": assumed_value,
                "observed_win_rate_proxy": round(win_rate, 6),
                "assumed_cycle_days": cycle_days,
                "sales_velocity_cad_per_day": round(velocity, 2),
                "review_queue_rows": int(review["representative"].astype(str).eq(str(representative)).sum()),
            }
        )
    rollup = pd.DataFrame(rows).sort_values(["leads", "conversations", "representative"], ascending=[False, False, True]).reset_index(drop=True)
    rollup["leaderboard_rank"] = np.arange(1, len(rollup) + 1)
    return rollup, review
