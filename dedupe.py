"""Deterministic cross-source and cross-border business canonicalization."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import numpy as np
import pandas as pd

from engine import haversine_km, normalize_address_key


def normalized_name(value: Any) -> str:
    value = re.sub(r"\b(?:inc|incorporated|ltd|limited|corp|corporation|llp)\b", "", str(value or "").casefold())
    return re.sub(r"[^a-z0-9]+", "", value)


def _candidate_key(row: pd.Series) -> str:
    address = normalize_address_key(row.get("full_address", ""), "")
    name = normalized_name(row.get("name", ""))
    postcode = re.sub(r"[^a-z0-9]+", "", str(row.get("address_postcode", "")).casefold())
    basis = "|".join(value for value in (name, address, postcode) if value)
    if not basis:
        basis = str(row.get("osm_id", ""))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:20]


def canonicalize_candidates(frame: pd.DataFrame, boundary_radius_m: float = 100.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return one canonical row plus an explicit merge log.

    Exact source IDs win first. Remaining same-name candidates merge only when
    they share a normalized address/postcode or are within the conservative
    boundary radius. The survivor is deterministic: highest reliability, most
    complete address, then lexical source ID.
    """
    if frame.empty:
        return frame.copy(), pd.DataFrame(columns=["dropped_id", "kept_id", "rule", "distance_m"])
    required = {"name", "lat", "lon", "municipality", "osm_id", "source_reliability"}
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise ValueError(f"dedupe input missing columns: {missing}")
    work = frame.copy().reset_index(drop=True)
    work["_name"] = work["name"].map(normalized_name)
    work["_address"] = [normalize_address_key(row.get("full_address", ""), "") for _, row in work.iterrows()]
    work["_postcode"] = work.get("address_postcode", pd.Series("", index=work.index)).astype(str).str.replace(r"\W+", "", regex=True).str.casefold()
    work["_address_quality"] = work.get("address_quality", pd.Series("", index=work.index)).astype(str).map(
        {"complete_with_postcode": 3, "complete_street_address": 2, "partial": 1, "missing": 0}
    ).fillna(0)
    work["_reliability"] = pd.to_numeric(work["source_reliability"], errors="coerce").fillna(0.0)
    keep = np.ones(len(work), dtype=bool)
    merges: list[dict[str, Any]] = []
    grouped = work.groupby("_name", sort=True, dropna=False)
    for name, group in grouped:
        if not name or len(group) < 2:
            continue
        ordered = group.sort_values(["_reliability", "_address_quality", "osm_id"], ascending=[False, False, True])
        survivors: list[int] = []
        for index in ordered.index:
            duplicate_of: int | None = None
            rule = ""
            distance_m = float("nan")
            for survivor in survivors:
                same_address = bool(work.at[index, "_address"] and work.at[index, "_address"] == work.at[survivor, "_address"])
                same_postcode = bool(work.at[index, "_postcode"] and work.at[index, "_postcode"] == work.at[survivor, "_postcode"])
                distance_m = float(
                    haversine_km(
                        work.at[index, "lat"], work.at[index, "lon"], work.at[survivor, "lat"], work.at[survivor, "lon"]
                    )
                    * 1000.0
                )
                if same_address or same_postcode or distance_m <= boundary_radius_m:
                    duplicate_of = survivor
                    rule = "same_name+address" if same_address else "same_name+postcode" if same_postcode else "same_name+within_100m"
                    break
            if duplicate_of is None:
                survivors.append(index)
            else:
                keep[index] = False
                merges.append(
                    {
                        "dropped_id": work.at[index, "osm_id"],
                        "kept_id": work.at[duplicate_of, "osm_id"],
                        "rule": rule,
                        "distance_m": round(distance_m, 3),
                        "dropped_municipality": work.at[index, "municipality"],
                        "kept_municipality": work.at[duplicate_of, "municipality"],
                    }
                )
    canonical = work.loc[keep].drop(columns=["_name", "_address", "_postcode", "_address_quality", "_reliability"])
    canonical = canonical.sort_values("osm_id").reset_index(drop=True)
    canonical["canonical_business_id"] = canonical.apply(_candidate_key, axis=1)
    if canonical["canonical_business_id"].duplicated().any():
        # Extremely conservative final guard; IDs remain stable and collision is visible.
        canonical["canonical_business_id"] = [
            hashlib.sha256(f"{value}|{osm_id}".encode("utf-8")).hexdigest()[:20]
            for value, osm_id in zip(canonical["canonical_business_id"], canonical["osm_id"], strict=True)
        ]
    return canonical, pd.DataFrame(merges)
