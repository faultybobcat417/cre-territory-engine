#!/usr/bin/env python3
"""Machine-check the generated daily artifacts against core acceptance constraints."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

from engine import OUTPUT_COLUMNS, load_config, normalize_address_key
from workbook_validation import validate_xlsx_tables


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    output_dir = Path("outputs") / str(config["date"])
    csv_path = output_dir / "daily_list.csv"
    map_path = output_dir / "daily_map.html"
    workbook_path = output_dir / "daily_list.xlsx"
    manifest_path = output_dir / "run_manifest.json"
    required_artifacts = [
        csv_path,
        map_path,
        workbook_path,
        manifest_path,
        output_dir / "daily_map_online.html",
        output_dir / "day_schedule.csv",
        output_dir / "daily_route.ics",
        output_dir / "week_plan.csv",
        output_dir / "territories.geojson",
        output_dir / "territory_assignments.csv",
        output_dir / "rep_daily_routes.csv",
        output_dir / "leads_export.csv",
        output_dir / "candidates.csv",
        output_dir / "intel.csv",
        output_dir / "lease_expiries.csv",
        output_dir / "manager_rollup.csv",
        output_dir / "review_queue.csv",
        output_dir / "interaction_timeline.csv",
        output_dir / "market_changes.csv",
    ]
    for path in required_artifacts:
        assert path.exists() and path.stat().st_size > 0, f"missing/empty output: {path}"

    daily = pd.read_csv(csv_path)
    assert daily.shape == (10, 15), daily.shape
    assert list(daily.columns) == OUTPUT_COLUMNS, list(daily.columns)
    assert not daily.isna().any().any(), "null output cell"
    assert not daily.astype(str).apply(lambda col: col.str.strip().eq("")).any().any(), "blank output cell"
    assert daily["name"].nunique() == 10, "duplicate business name"
    narrative_pairs = daily["conversation angle"].astype(str) + "\n" + daily["field instruction"].astype(str)
    assert narrative_pairs.nunique() == 10, "route narratives are templated duplicates"
    assert sorted(daily["route position"].astype(int).tolist()) == list(range(1, 11)), "bad route positions"

    snapshot = pd.read_csv(config["snapshot_path"], usecols=["name", "osm_id", "source_url"])
    audit = pd.read_csv(output_dir / "audit_candidates.csv")
    joined = audit.merge(snapshot, on="osm_id", how="inner", validate="one_to_one")
    assert len(joined) == 10, f"snapshot join {len(joined)}/10"
    assert audit["osm_id"].nunique() == 10, "duplicate osm_id"
    constraints = config["selection_constraints"]
    self_addresses = daily.apply(
        lambda row: normalize_address_key(row["full address"], row["municipality"]), axis=1
    )
    assert self_addresses.value_counts().max() <= int(constraints["max_per_address"])
    assert daily["category"].value_counts().max() <= int(constraints["max_per_category"])

    page = map_path.read_text(encoding="utf-8")
    assert not re.search(r'<script[^>]+src="https?://|<link[^>]+href="https?://', page), "remote map runtime dependency"
    assert "OpenStreetMap contributors" in page, "OSM attribution missing"
    marker_count = page.count("L.marker(")
    polyline_count = page.count("L.polyline(")
    assert marker_count == 11, f"expected 11 start/route markers, found {marker_count}"
    assert polyline_count >= 1, "route polyline missing"
    online_page = (output_dir / "daily_map_online.html").read_text(encoding="utf-8")
    assert "World_Imagery" in online_page and "leaflet.draw/1.0.4" in online_page
    assert "Export GeoJSON" in online_page and "Polygon note" in online_page
    assert "Online satellite view" in online_page and "Offline geometry view" not in online_page
    assert "All scored candidates (canvas)" in page

    schedule = pd.read_csv(output_dir / "day_schedule.csv")
    week = pd.read_csv(output_dir / "week_plan.csv")
    assignments = pd.read_csv(output_dir / "territory_assignments.csv")
    rep_routes = pd.read_csv(output_dir / "rep_daily_routes.csv")
    leads = pd.read_csv(output_dir / "leads_export.csv", keep_default_na=False)
    candidates = pd.read_csv(output_dir / "candidates.csv", keep_default_na=False)
    intel = pd.read_csv(output_dir / "intel.csv", keep_default_na=False)
    within_workday = schedule["within_workday"].astype(str).str.casefold().eq("true")
    assert len(schedule) == 10 and within_workday.all()
    assert len(week) == 50 and week["plan_date"].nunique() == 5
    for _, group in week.groupby("plan_date"):
        week_addresses = group.apply(
            lambda row: normalize_address_key(row["full_address"], row["municipality"]), axis=1
        )
        assert week_addresses.value_counts().max() <= int(constraints["max_per_address"])
        assert group["category"].value_counts().max() <= int(constraints["max_per_category"])
    assert assignments.groupby("territory_representative").size().nunique() == 1
    rep_counts = rep_routes.groupby("territory_representative")["osm_id"].nunique()
    assert len(rep_routes) == 20 and rep_counts.eq(10).all(), rep_counts.to_dict()
    assert not rep_routes["osm_id"].duplicated().any(), "rep daily route collision"
    assert len(leads) == 10 and leads["record_id"].nunique() == 10
    assert "contact_available" in leads and leads["contact_available"].astype(str).str.casefold().isin({"true", "false"}).all()
    assert not leads.astype(str).apply(lambda column: column.str.casefold().eq("nan")).any().any()
    assert len(candidates) == candidates["osm_id"].nunique()
    assert int(candidates["IN_ROUTE"].astype(str).str.casefold().eq("true").sum()) == 10
    assert sorted(candidates.loc[candidates["IN_ROUTE"].astype(str).str.casefold().eq("true"), "route_position"].astype(int).tolist()) == list(range(1, 11))
    assert {"priority_score", "risk_adjusted_score", "uncertainty_index", "transit_access_score", "lease_expiry_score", "chain_flag"}.issubset(candidates.columns)
    assert len(intel) == 10 and intel["osm_id"].nunique() == 10
    assert intel["research_steps"].nunique() == 10
    assert not intel["research_steps"].astype(str).str.contains(r"\b(?:nan|none|null)\b", case=False, regex=True).any()
    assert leads["lead_source"].eq("CRE Territory Engine v5").all()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    workbook_receipt = validate_xlsx_tables(workbook_path)
    assert manifest["snapshot_join_verified"] == 10
    assert len(manifest["recommendation_osm_ids"]) == 10
    assert manifest["candidate_counts"]["minimum_confidence_filter"] >= 10
    assert manifest["operations"]["day_schedule_within_workday"] is True
    assert manifest["operations"]["week_plan_business_days"] == 5
    assert manifest["operations"]["week_plan_constraints_relaxed"] is False
    assert manifest["operations"]["full_candidate_universe_rows"] == len(candidates)
    assert manifest["operations"]["assignment_zero_overlap"] is True
    assert manifest["operations"]["assignment_load_range"] <= 1
    assert manifest["operations"]["rep_daily_route_rows"] == 20
    assert manifest["operations"]["rep_daily_routes_zero_overlap"] is True
    print("OUTPUT VERIFICATION PASSED")
    print(f"daily_shape={daily.shape[0]}x{daily.shape[1]} required_fields_blank=0")
    print(f"snapshot_join={len(joined)}/10 duplicate_osm_ids=0")
    print(
        f"map_remote_runtime_dependencies=0 markers={marker_count} "
        f"route_polylines={polyline_count} osm_attribution=present"
    )
    print(f"workbook_bytes={workbook_path.stat().st_size} manifest_seed={manifest['seed']}")
    print(
        f"workbook_table_parts={workbook_receipt['table_count']} "
        "headers_exact=true repair_required=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
