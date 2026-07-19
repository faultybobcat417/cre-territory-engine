"""Config-driven v5 expiry, transit, vacancy-context, and chain signals."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree


EARTH_RADIUS_KM = 6371.0088


def _truthy(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.casefold().isin({"true", "1", "yes", "y"})


def _name_key(value: Any) -> str:
    value = re.sub(r"\b(?:inc|incorporated|ltd|limited|corp|corporation|llp)\b", "", str(value or "").casefold())
    return re.sub(r"[^a-z0-9]+", "", value)


def add_v5_signals(
    frame: pd.DataFrame,
    config: dict[str, Any],
    feedback: pd.DataFrame,
    as_of: pd.Timestamp,
) -> tuple[pd.DataFrame, list[str], dict[str, Any]]:
    settings = config.get("v5_signals", {})
    degraded: list[str] = []
    receipt: dict[str, Any] = {}
    work = frame.copy()

    # Lease expiry is accepted only from non-quarantined field observations.
    work["lease_expiry_date"] = ""
    work["lease_expiry_days"] = np.nan
    work["lease_expiry_score"] = 0.0
    if "lease_expiry_date" in feedback.columns and not feedback.empty:
        accepted = feedback[
            feedback["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
            & ~_truthy(feedback["quarantined"])
        ].copy()
        accepted["_expiry"] = pd.to_datetime(accepted["lease_expiry_date"], utc=True, errors="coerce")
        accepted["_recorded"] = pd.to_datetime(accepted["recorded_at"], utc=True, errors="coerce")
        accepted = accepted[accepted["_expiry"].notna()].sort_values(["_recorded", "osm_id"])
        latest = accepted.drop_duplicates("osm_id", keep="last").set_index("osm_id")
        curves = settings.get("expiry_curves_months", {})
        default_curve = settings.get("default_expiry_curve_months", {"lead": 12.0, "width": 8.0})
        for index, row in work.iterrows():
            osm_id = str(row["osm_id"])
            if osm_id not in latest.index:
                continue
            expiry = latest.at[osm_id, "_expiry"]
            if isinstance(expiry, pd.Series):
                expiry = expiry.iloc[-1]
            days = float((expiry - as_of).total_seconds() / 86400.0)
            curve = curves.get(str(row["category"]), default_curve)
            lead_days = float(curve["lead"]) * 30.4375
            width_days = max(float(curve["width"]) * 30.4375, 1.0)
            score = math.exp(-0.5 * ((days - lead_days) / width_days) ** 2)
            # Recently expired leases retain urgency, but decay faster after six months.
            if days < 0:
                score *= math.exp(days / (6.0 * 30.4375))
            work.at[index, "lease_expiry_date"] = expiry.date().isoformat()
            work.at[index, "lease_expiry_days"] = days
            work.at[index, "lease_expiry_score"] = float(np.clip(score, 0.0, 1.0))
        receipt["lease_expiry"] = {
            "accepted_field_records": int(len(accepted)),
            "matched_candidates": int(work["lease_expiry_date"].astype(str).ne("").sum()),
            "evidence_status": "FIELD_OBSERVED_ONLY",
        }
    else:
        degraded.append("lease_expiry_field_observations_unavailable")
        receipt["lease_expiry"] = {"accepted_field_records": 0, "matched_candidates": 0}

    # Transit source can be municipal GTFS or OSM, but must carry source metadata.
    work["transit_distance_km"] = np.nan
    work["transit_access_score"] = 0.0
    transit_path = Path(settings.get("transit_stops_path", ""))
    if transit_path.is_file() and transit_path.stat().st_size > 0:
        stops = pd.read_csv(transit_path, low_memory=False)
        required = {"lat", "lon", "source_url"}
        missing = sorted(required.difference(stops.columns))
        if missing:
            raise ValueError(f"transit source missing columns: {missing}")
        stops = stops[
            pd.to_numeric(stops["lat"], errors="coerce").notna()
            & pd.to_numeric(stops["lon"], errors="coerce").notna()
        ].copy()
        if not stops.empty:
            stop_tree = BallTree(np.radians(stops[["lat", "lon"]].to_numpy(dtype=float)), metric="haversine")
            distances = stop_tree.query(
                np.radians(work[["lat", "lon"]].to_numpy(dtype=float)), k=1, return_distance=True
            )[0][:, 0] * EARTH_RADIUS_KM
            work["transit_distance_km"] = distances
            work["transit_access_score"] = np.exp(
                -distances / float(settings.get("transit_decay_km", 0.75))
            )
        receipt["transit"] = {
            "path": str(transit_path),
            "stops": int(len(stops)),
            "candidate_distance_coverage": int(work["transit_distance_km"].notna().sum()),
            "sources": sorted(stops["source_url"].astype(str).unique().tolist())[:20],
        }
    else:
        degraded.append("transit_stop_source_unavailable")
        receipt["transit"] = {"path": str(transit_path), "stops": 0}

    # Vacancy is a market-context input, not a candidate-level fact. Missing
    # contexts receive a neutral score and are explicitly marked unavailable.
    work["vacancy_context_score"] = float(settings.get("neutral_vacancy_score", 0.5))
    work["vacancy_context_status"] = "UNAVAILABLE_NEUTRAL"
    work["vacancy_context_source_url"] = ""
    vacancy_path = Path(settings.get("vacancy_context_path", ""))
    contexts = pd.DataFrame()
    if vacancy_path.is_file() and vacancy_path.stat().st_size > 0:
        contexts = pd.read_csv(vacancy_path, dtype=str, keep_default_na=False)
        required = {"municipality", "context_score", "evidence_status", "source_url"}
        missing = sorted(required.difference(contexts.columns))
        if missing:
            raise ValueError(f"vacancy context missing columns: {missing}")
        lookup = contexts.drop_duplicates("municipality", keep="last").set_index("municipality")
        for index, city in work["municipality"].astype(str).items():
            if city not in lookup.index:
                continue
            record = lookup.loc[city]
            score = pd.to_numeric(pd.Series([record["context_score"]]), errors="coerce").iloc[0]
            if pd.isna(score):
                continue
            work.at[index, "vacancy_context_score"] = float(np.clip(score, 0.0, 1.0))
            work.at[index, "vacancy_context_status"] = str(record["evidence_status"])
            work.at[index, "vacancy_context_source_url"] = str(record["source_url"])
        receipt["vacancy"] = {
            "path": str(vacancy_path),
            "contexts": int(len(contexts)),
            "measured_candidate_contexts": int(work["vacancy_context_status"].ne("UNAVAILABLE_NEUTRAL").sum()),
        }
    if contexts.empty or work["vacancy_context_status"].eq("UNAVAILABLE_NEUTRAL").any():
        degraded.append("commercial_vacancy_context_incomplete")

    # Chain flag uses an explicit source brand or repeated normalized business
    # names; it does not infer ownership or a decision maker.
    brand = work.get("brand", pd.Series("", index=work.index)).fillna("").astype(str).str.strip()
    name_keys = work["name"].map(_name_key)
    repeated = name_keys.map(name_keys.value_counts()).fillna(0).ge(int(settings.get("chain_minimum_locations", 3)))
    work["chain_flag"] = brand.ne("") | repeated
    work["chain_basis"] = np.where(brand.ne(""), "OSM brand tag", np.where(repeated, "repeated normalized name", "none"))
    work["corporate_playbook_fit"] = work["chain_flag"].astype(float)
    receipt["chain"] = {
        "flagged_candidates": int(work["chain_flag"].sum()),
        "brand_tagged": int(brand.ne("").sum()),
        "repeated_name_flagged": int((~brand.ne("") & repeated).sum()),
    }
    return work, sorted(set(degraded)), receipt
