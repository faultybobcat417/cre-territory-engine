#!/usr/bin/env python3
"""Fetch one municipality's OSM business snapshot without optional road queries."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from fetch_data import MIRRORS, parse_elements, post_overpass, query_for
from engine import load_config
from network_resilience import ResilientHTTPClient


OSM_RELATIONS = {
    "Vaughan": 324212,
    "Burlington": 2407513,
    "Kitchener": 2062153,
    "Waterloo": 2062154,
    "Guelph": 7486148,
    "London": 7485368,
    "Ajax": 2408837,
    "Pickering": 2408836,
    "Whitby": 2408838,
    "Oshawa": 333748,
    "Niagara Falls": 2388057,
    "Barrie": 6609999,
    "Peterborough": 7473849,
}


def relation_query(municipality: str) -> str:
    relation_id = OSM_RELATIONS[municipality]
    return f'''[out:json][timeout:120];
rel({relation_id})->.r;
.r map_to_area -> .a;
(
  nwr["name"]["shop"](area.a);
  nwr["name"]["office"](area.a);
  nwr["name"]["industrial"](area.a);
  nwr["name"]["building"="warehouse"](area.a);
  nwr["name"]["amenity"~"^(restaurant|cafe|fast_food|dentist|clinic|hospital)$"](area.a);
  nwr["name"]["craft"](area.a);
  nwr["name"]["disused:shop"](area.a);
  nwr["name"]["abandoned:shop"](area.a);
  nwr["name"]["shop"="vacant"](area.a);
);
out center tags meta qt;'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("municipality")
    parser.add_argument("--config", default="config_v5.yaml")
    parser.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    parser.add_argument("--output-root", type=Path, default=Path("data/v5_osm"))
    args = parser.parse_args()
    client = ResilientHTTPClient(load_config(args.config)["network"])
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    attempts = []
    accepted = None
    accepted_mirror = ""
    query = relation_query(args.municipality) if args.municipality in OSM_RELATIONS else query_for(args.municipality)
    for mirror in MIRRORS:
        try:
            payload = post_overpass(mirror, query, timeout=180, client=client)
            frame = pd.DataFrame(parse_elements(payload, args.municipality, fetched_at))
            if not frame.empty:
                frame = frame.drop_duplicates("osm_id").sort_values("osm_id").reset_index(drop=True)
            if len(frame) < 25:
                attempts.append({"url": mirror, "status": "rejected_low_count", "rows": len(frame)})
                continue
            if not (frame["lat"].between(42.5, 44.5) & frame["lon"].between(-81.5, -78.0)).all():
                attempts.append({"url": mirror, "status": "rejected_bounds", "rows": len(frame)})
                continue
            accepted, accepted_mirror = frame, mirror
            attempts.append({"url": mirror, "status": "accepted", "rows": len(frame)})
            break
        except Exception as exc:
            attempts.append({"url": mirror, "status": "failed", "rows": 0, "error": f"{type(exc).__name__}: {exc}"})
    city_dir = args.output_root / args.municipality.casefold().replace(" ", "_") / args.date
    city_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = city_dir / "receipt.json"
    if accepted is None:
        receipt_path.write_text(json.dumps({"municipality": args.municipality, "fetched_at": fetched_at, "status": "failed", "attempts": attempts}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        raise RuntimeError(f"no accepted OSM snapshot for {args.municipality}")
    snapshot_path = city_dir / "osm.csv"
    accepted.to_csv(snapshot_path, index=False, lineterminator="\n")
    receipt = {
        "municipality": args.municipality,
        "snapshot_date": args.date,
        "fetched_at": fetched_at,
        "status": "accepted",
        "accepted_mirror": accepted_mirror,
        "rows": int(len(accepted)),
        "complete_address_rows": int(accepted["address_quality"].isin({"complete_with_postcode", "complete_street_address"}).sum()),
        "snapshot_path": str(snapshot_path),
        "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        "attempts": attempts,
        "network_receipts": client.receipts,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
