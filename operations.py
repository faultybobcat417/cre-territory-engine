"""Deterministic field-operations artifacts built from scored engine records."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


EARTH_RADIUS_KM = 6371.0088


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    values = np.radians([lat1, lon1, lat2, lon2])
    dlat, dlon = values[2] - values[0], values[3] - values[1]
    part = math.sin(dlat / 2) ** 2 + math.cos(values[0]) * math.cos(values[2]) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(max(0.0, min(1.0, part))))


def _route(frame: pd.DataFrame, start: dict[str, Any]) -> pd.DataFrame:
    remaining = set(frame.index)
    order: list[Any] = []
    lat, lon = float(start["lat"]), float(start["lon"])
    while remaining:
        chosen = min(
            remaining,
            key=lambda index: (
                distance_km(lat, lon, float(frame.at[index, "lat"]), float(frame.at[index, "lon"])),
                str(frame.at[index, "osm_id"]),
            ),
        )
        order.append(chosen)
        remaining.remove(chosen)
        lat, lon = float(frame.at[chosen, "lat"]), float(frame.at[chosen, "lon"])
    result = frame.loc[order].copy().reset_index(drop=True)
    result["route_position"] = np.arange(1, len(result) + 1)
    return result


def build_day_schedule(routed: pd.DataFrame, config: dict[str, Any], date: str | None = None) -> pd.DataFrame:
    settings = config["day_planning"]
    work_date = date or str(config["date"])
    current = datetime.fromisoformat(f"{work_date}T{settings['workday_start']}:00")
    workday_end = datetime.fromisoformat(f"{work_date}T{settings['workday_end']}:00")
    lunch_start = datetime.fromisoformat(f"{work_date}T{settings['lunch_start']}:00")
    lunch_end = lunch_start + timedelta(minutes=float(settings["lunch_minutes"]))
    dwell = float(settings["dwell_minutes"])
    speed = float(config["geography"]["average_driving_speed_kmh"])
    multiplier = float(config["geography"]["driving_distance_multiplier"])
    lat, lon = float(config["start_location"]["lat"]), float(config["start_location"]["lon"])
    rows: list[dict[str, Any]] = []
    for _, row in routed.sort_values("route_position").iterrows():
        travel_minutes = distance_km(lat, lon, float(row["lat"]), float(row["lon"])) * multiplier / speed * 60
        arrival = current + timedelta(minutes=travel_minutes)
        if lunch_start <= arrival < lunch_end or (arrival < lunch_start < arrival + timedelta(minutes=dwell)):
            arrival = lunch_end
        departure = arrival + timedelta(minutes=dwell)
        rows.append(
            {
                "route_position": int(row["route_position"]),
                "name": str(row["name"]),
                "osm_id": str(row["osm_id"]),
                "full_address": str(row["full_address"]),
                "municipality": str(row["municipality"]),
                "arrival_local": arrival.isoformat(timespec="minutes"),
                "departure_local": departure.isoformat(timespec="minutes"),
                "travel_minutes": round(travel_minutes, 1),
                "dwell_minutes": dwell,
                "lat": float(row["lat"]),
                "lon": float(row["lon"]),
                "within_workday": bool(departure <= workday_end),
            }
        )
        current, lat, lon = departure, float(row["lat"]), float(row["lon"])
    return pd.DataFrame(rows)


def write_ics(schedule: pd.DataFrame, path: Path, representative: str) -> None:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CRE Territory Engine//v3//EN", "CALSCALE:GREGORIAN"]
    for row in schedule.itertuples(index=False):
        start = datetime.fromisoformat(row.arrival_local).strftime("%Y%m%dT%H%M%S")
        end = datetime.fromisoformat(row.departure_local).strftime("%Y%m%dT%H%M%S")
        uid = hashlib.sha256(f"{row.osm_id}|{row.arrival_local}|{representative}".encode()).hexdigest()[:24]
        summary = str(row.name).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        location = str(row.full_address).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}@cre-territory-engine.local",
                f"DTSTART;TZID=America/Toronto:{start}",
                f"DTEND;TZID=America/Toronto:{end}",
                f"SUMMARY:{summary}",
                f"LOCATION:{location}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


def build_week_plan(
    scored: pd.DataFrame, config: dict[str, Any], feedback: pd.DataFrame | None = None
) -> pd.DataFrame:
    days = pd.bdate_range(str(config["date"]), periods=5)
    per_day = int(config["number_of_recommendations"])
    work = scored.copy()
    resurfaced_ids: set[str] = set()
    overdue_ids: set[str] = set()
    if feedback is not None and not feedback.empty:
        outcomes = feedback["outcome"].astype(str).str.strip().str.casefold()
        reasons = feedback["failure_reason"].astype(str).str.strip().str.casefold()
        due = pd.to_datetime(feedback["follow_up_due"], errors="coerce")
        plan_end = days[-1].normalize()
        follow_up = feedback["follow_up_required"].astype(str).str.casefold().isin({"true", "1", "yes"})
        valid = (
            (outcomes.isin({"not_home", "missed_visit"}) | reasons.str.contains("not home", regex=False) | follow_up)
            & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
            & (due.isna() | (due <= plan_end))
        )
        resurfaced_ids = set(feedback.loc[valid, "osm_id"].astype(str))
        overdue = follow_up & due.notna() & (due < days[0].normalize()) & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
        overdue_ids = set(feedback.loc[overdue, "osm_id"].astype(str))
    work["resurfaced"] = work["osm_id"].astype(str).isin(resurfaced_ids)
    work["overdue_follow_up"] = work["osm_id"].astype(str).isin(overdue_ids)
    rank_column = "ranking_score" if "ranking_score" in work.columns else "priority_score"
    pool = work.sort_values(
        ["overdue_follow_up", "resurfaced", rank_column, "osm_id"], ascending=[False, False, False, True]
    ).copy()
    constraints = config["selection_constraints"]
    daily_indexes: list[list[Any]] = [[] for _ in days]
    daily_address: list[dict[str, int]] = [{} for _ in days]
    daily_category: list[dict[str, int]] = [{} for _ in days]
    daily_engine: list[dict[str, int]] = [{} for _ in days]

    def address_key(row: pd.Series) -> str:
        from engine import normalize_address_key

        return normalize_address_key(row["full_address"], row["municipality"])

    for index, row in pool.iterrows():
        address = address_key(row)
        category = str(row["category"])
        engine = str(row["recommended_engine"])
        for day_number in sorted(range(len(days)), key=lambda value: (len(daily_indexes[value]), value)):
            if len(daily_indexes[day_number]) >= per_day:
                continue
            if daily_address[day_number].get(address, 0) >= int(constraints["max_per_address"]):
                continue
            if daily_category[day_number].get(category, 0) >= int(constraints["max_per_category"]):
                continue
            if daily_engine[day_number].get(engine, 0) >= int(constraints["max_per_engine"]):
                continue
            daily_indexes[day_number].append(index)
            daily_address[day_number][address] = daily_address[day_number].get(address, 0) + 1
            daily_category[day_number][category] = daily_category[day_number].get(category, 0) + 1
            daily_engine[day_number][engine] = daily_engine[day_number].get(engine, 0) + 1
            break
        if all(len(indexes) == per_day for indexes in daily_indexes):
            break
    constraints_relaxed = False
    if not all(len(indexes) == per_day for indexes in daily_indexes):
        constraints_relaxed = True
        assigned = {index for indexes in daily_indexes for index in indexes}
        for index in pool.index:
            if index in assigned:
                continue
            day_number = min(range(len(days)), key=lambda value: (len(daily_indexes[value]), value))
            if len(daily_indexes[day_number]) < per_day:
                daily_indexes[day_number].append(index)
                assigned.add(index)
            if all(len(indexes) == per_day for indexes in daily_indexes):
                break
    if not all(len(indexes) == per_day for indexes in daily_indexes):
        raise ValueError("week plan requires at least 50 distinct eligible candidates")
    rows: list[pd.DataFrame] = []
    for day_number, day in enumerate(days):
        group = pool.loc[daily_indexes[day_number]].copy()
        group = _route(group, config["start_location"])
        group = group.sort_values(
            ["overdue_follow_up", "resurfaced", "route_position"],
            ascending=[False, False, True],
        ).reset_index(drop=True)
        group["route_position"] = np.arange(1, len(group) + 1)
        schedule = build_day_schedule(group, config, day.date().isoformat())
        group = group.merge(schedule[["osm_id", "arrival_local", "departure_local"]], on="osm_id", how="left")
        group["plan_date"] = day.date().isoformat()
        group["day_number"] = day_number + 1
        rows.append(group)
    result = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    columns = [
        "plan_date",
        "day_number",
        "route_position",
        "name",
        "osm_id",
        "full_address",
        "municipality",
        "category",
        "recommended_engine",
        "priority_score",
        "arrival_local",
        "departure_local",
        "resurfaced",
        "overdue_follow_up",
    ]
    result = result[columns]
    result.attrs["concentration_constraints_relaxed"] = constraints_relaxed
    return result


def balanced_territories(scored: pd.DataFrame, config: dict[str, Any]) -> tuple[dict[str, Any], pd.DataFrame]:
    representatives = int(config["day_planning"]["representatives"])
    pool_size = representatives * 25
    rank_column = "ranking_score" if "ranking_score" in scored.columns else "priority_score"
    pool = scored.sort_values([rank_column, "osm_id"], ascending=[False, True]).head(pool_size).copy()
    pool = pool.sort_values(["lon", "lat", "osm_id"]).reset_index(drop=True)
    assignments: list[pd.DataFrame] = []
    features: list[dict[str, Any]] = []
    for rep_index, indexes in enumerate(np.array_split(np.arange(len(pool)), representatives), start=1):
        group = pool.iloc[indexes].copy()
        representative = f"Rep {rep_index}"
        group["territory_representative"] = representative
        assignments.append(group)
        min_lat, max_lat = float(group["lat"].min()), float(group["lat"].max())
        min_lon, max_lon = float(group["lon"].min()), float(group["lon"].max())
        pad = 0.002
        ring = [
            [min_lon - pad, min_lat - pad],
            [max_lon + pad, min_lat - pad],
            [max_lon + pad, max_lat + pad],
            [min_lon - pad, max_lat + pad],
            [min_lon - pad, min_lat - pad],
        ]
        features.append(
            {
                "type": "Feature",
                "properties": {"representative": representative, "candidate_count": int(len(group))},
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        )
    assignment = pd.concat(assignments, ignore_index=True)
    return {"type": "FeatureCollection", "features": features}, assignment


def build_leads_export(routed: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    def clean(value: Any) -> str:
        return "" if pd.isna(value) else str(value).strip()

    rows = []
    for _, row in routed.sort_values("route_position").iterrows():
        rows.append(
            {
                "record_id": str(row["osm_id"]),
                "company_name": str(row["name"]),
                "street": str(row["full_address"]),
                "city": str(row["municipality"]),
                "state_province": "ON",
                "postal_code": clean(row.get("address_postcode", "")),
                "country": "CA",
                "website": clean(row.get("website", "")),
                "phone": clean(row.get("phone", "")),
                "lead_status": "New",
                "lead_source": "CRE Territory Engine v5",
                "owner": str(config["representative"]),
                "opportunity_type": str(row["opportunity_type"]),
                "priority_score": round(float(row["priority_score"]), 2),
                "confidence_band": str(row["confidence_band"]),
                "next_activity_type": "Field visit",
                "description": f"Public business-location lead; verify CRE need in person. Municipal match={bool(row['municipal_match'])}.",
                "osm_id": str(row["osm_id"]),
                "source_url": str(row["source_url"]),
                "municipal_source_url": clean(row.get("municipal_source_url", "")),
                "contact_available": bool(clean(row.get("website", "")) or clean(row.get("phone", ""))),
            }
        )
    return pd.DataFrame(rows)


def write_geojson(payload: dict[str, Any], path: Path) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
