#!/usr/bin/env python3
"""Detect auditable OSM snapshot deltas and municipal permit-stream spikes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


CHANGE_COLUMNS = [
    "change_type",
    "municipality",
    "grid_lat",
    "grid_lon",
    "osm_id",
    "category_before",
    "category_after",
    "recent_count",
    "baseline_count",
    "rate_ratio",
    "evidence",
    "source_url",
]


def detect_market_changes(
    current: pd.DataFrame,
    previous: pd.DataFrame | None,
    municipal: pd.DataFrame,
    config: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    settings = config["market_change"]
    decimals = int(settings["grid_decimal_places"])
    records: list[dict[str, Any]] = []
    previous_available = previous is not None and not previous.empty
    if previous_available:
        required = {"osm_id", "municipality", "category", "lat", "lon", "source_url"}
        for label, frame in (("current", current), ("previous", previous)):
            missing = sorted(required.difference(frame.columns))
            if missing:
                raise ValueError(f"{label} snapshot missing columns: {missing}")
            if frame["osm_id"].duplicated().any():
                raise ValueError(f"{label} snapshot contains duplicate osm_id values")
        joined = previous.merge(
            current,
            on="osm_id",
            how="outer",
            suffixes=("_before", "_after"),
            indicator=True,
        )
        for _, row in joined.iterrows():
            if row["_merge"] == "left_only":
                change_type = "removed_location"
            elif row["_merge"] == "right_only":
                change_type = "added_location"
            elif str(row["category_before"]) != str(row["category_after"]):
                change_type = "category_shift"
            else:
                continue
            municipality = row.get("municipality_after") or row.get("municipality_before") or ""
            lat = row.get("lat_after") if pd.notna(row.get("lat_after")) else row.get("lat_before")
            lon = row.get("lon_after") if pd.notna(row.get("lon_after")) else row.get("lon_before")
            source_url = row.get("source_url_after") or row.get("source_url_before") or ""
            records.append(
                {
                    "change_type": change_type,
                    "municipality": municipality,
                    "grid_lat": round(float(lat), decimals),
                    "grid_lon": round(float(lon), decimals),
                    "osm_id": row["osm_id"],
                    "category_before": row.get("category_before", ""),
                    "category_after": row.get("category_after", ""),
                    "recent_count": 0,
                    "baseline_count": 0,
                    "rate_ratio": 0.0,
                    "evidence": "MEASURED snapshot delta; removal is not proof of business closure",
                    "source_url": source_url,
                }
            )

        removed = pd.DataFrame([record for record in records if record["change_type"] == "removed_location"])
        if not removed.empty:
            clusters = removed.groupby(["municipality", "grid_lat", "grid_lon"]).size()
            threshold = int(settings["closure_cluster_threshold"])
            for (municipality, grid_lat, grid_lon), count in clusters[clusters >= threshold].items():
                records.append(
                    {
                        "change_type": "removal_cluster",
                        "municipality": municipality,
                        "grid_lat": grid_lat,
                        "grid_lon": grid_lon,
                        "osm_id": "",
                        "category_before": "",
                        "category_after": "",
                        "recent_count": int(count),
                        "baseline_count": 0,
                        "rate_ratio": 0.0,
                        "evidence": "MEASURED clustered removals; field verification required before any closure claim",
                        "source_url": "",
                    }
                )

    permits = municipal[municipal.get("record_type", pd.Series(dtype=str)).eq("building_permit")].copy()
    if not permits.empty:
        permits["_event_time"] = pd.to_datetime(permits["event_date"], utc=True, errors="coerce")
        permits = permits[
            permits["_event_time"].notna() & permits["lat"].notna() & permits["lon"].notna()
        ].copy()
        permits["grid_lat"] = permits["lat"].astype(float).round(decimals)
        permits["grid_lon"] = permits["lon"].astype(float).round(decimals)
        as_of = pd.Timestamp(str(config["date"]), tz="UTC") + pd.Timedelta(days=1)
        recent_days = float(settings["recent_window_days"])
        baseline_days = float(settings["baseline_window_days"])
        recent_start = as_of - pd.Timedelta(days=recent_days)
        baseline_start = recent_start - pd.Timedelta(days=baseline_days)
        recent = permits[(permits["_event_time"] >= recent_start) & (permits["_event_time"] < as_of)]
        baseline = permits[
            (permits["_event_time"] >= baseline_start) & (permits["_event_time"] < recent_start)
        ]
        keys = ["municipality", "grid_lat", "grid_lon"]
        recent_counts = recent.groupby(keys).size()
        baseline_counts = baseline.groupby(keys).size()
        minimum = int(settings["minimum_recent_permits"])
        threshold = float(settings["permit_ratio_for_flag"])
        for key, recent_count in recent_counts.items():
            baseline_count = int(baseline_counts.get(key, 0))
            recent_rate = int(recent_count) / recent_days
            baseline_rate = baseline_count / baseline_days
            ratio = recent_rate / baseline_rate if baseline_rate > 0 else threshold
            if int(recent_count) < minimum or ratio < threshold:
                continue
            group = recent[
                recent["municipality"].eq(key[0])
                & recent["grid_lat"].eq(key[1])
                & recent["grid_lon"].eq(key[2])
            ].sort_values(["_event_time", "municipal_id"])
            records.append(
                {
                    "change_type": "permit_spike",
                    "municipality": key[0],
                    "grid_lat": key[1],
                    "grid_lon": key[2],
                    "osm_id": "",
                    "category_before": "",
                    "category_after": "",
                    "recent_count": int(recent_count),
                    "baseline_count": baseline_count,
                    "rate_ratio": round(float(ratio), 6),
                    "evidence": "MEASURED municipal permit-rate increase; not direct evidence of CRE intent",
                    "source_url": str(group.iloc[-1]["source_url"]),
                }
            )
    result = pd.DataFrame(records, columns=CHANGE_COLUMNS)
    receipt = {
        "previous_snapshot_available": bool(previous_available),
        "current_rows": int(len(current)),
        "previous_rows": int(len(previous)) if previous_available else 0,
        "municipal_rows": int(len(municipal)),
        "change_counts": {
            str(key): int(value)
            for key, value in result["change_type"].value_counts().sort_index().items()
        },
    }
    return result, receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    current = pd.read_csv(config["snapshot_path"])
    previous_path = Path(config.get("previous_snapshot_path") or "")
    previous = pd.read_csv(previous_path) if str(previous_path) and previous_path.is_file() else None
    municipal = pd.read_csv(config["municipal_path"])
    changes, receipt = detect_market_changes(current, previous, municipal, config)
    output_dir = Path("outputs") / str(config["date"])
    output_dir.mkdir(parents=True, exist_ok=True)
    changes.to_csv(output_dir / "market_changes.csv", index=False, lineterminator="\n")
    (output_dir / "market_change_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
