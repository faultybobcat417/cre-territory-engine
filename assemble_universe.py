#!/usr/bin/env python3
"""Assemble city OSM snapshots into one deduplicated, tier-labeled universe."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
import yaml

from dedupe import canonicalize_candidates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default="2026-07-19")
    parser.add_argument("--registry", type=Path, default=Path("municipalities.yaml"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/v5_universe"))
    parser.add_argument("--include-legacy", action="store_true")
    args = parser.parse_args()
    snapshot_path = args.output_dir / f"snapshot_{args.date}.csv"
    receipt_path = args.output_dir / f"receipt_{args.date}.json"
    if snapshot_path.exists():
        if not receipt_path.exists():
            raise RuntimeError(f"immutable universe snapshot is missing its receipt: {snapshot_path}")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("snapshot_sha256") != hashlib.sha256(snapshot_path.read_bytes()).hexdigest():
            raise RuntimeError(f"immutable universe snapshot hash mismatch: {snapshot_path}")
        print(json.dumps({**receipt, "status": "reused_verified_snapshot"}, indent=2, sort_keys=True))
        return 0
    registry = yaml.safe_load(args.registry.read_text(encoding="utf-8"))
    tiers = {record["name"]: int(record["tier"]) for record in registry["municipalities"]}
    paths = sorted(Path("data/v5_osm").glob("**/osm.csv"))
    paths.extend(sorted(Path("data/v5_osm/toronto").glob("snapshot_*.csv")))
    paths.extend(sorted(Path("data/v5_osm/hamilton").glob("snapshot_*.csv")))
    if args.include_legacy:
        paths.append(Path("data/snapshot_demo.csv"))
    paths = list(dict.fromkeys(path.resolve() for path in paths if path.exists()))
    if not paths:
        raise RuntimeError("no city snapshots found")
    frames = []
    input_receipts = []
    for path in paths:
        frame = pd.read_csv(path, low_memory=False)
        for column in ("website", "phone", "email", "opening_hours", "brand", "operational_status", "closed_evidence"):
            if column not in frame:
                frame[column] = ""
        if "is_anchor" not in frame:
            frame["is_anchor"] = False
        frame["coverage_tier"] = frame["municipality"].map(tiers)
        if frame["coverage_tier"].isna().any():
            raise RuntimeError(f"unregistered municipality in {path}")
        frames.append(frame)
        input_receipts.append(
            {
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "rows": int(len(frame)),
                "municipalities": sorted(frame["municipality"].astype(str).unique()),
            }
        )
    combined = pd.concat(frames, ignore_index=True, sort=False)
    exact_duplicates = int(combined["osm_id"].duplicated().sum())
    combined = combined.sort_values(["source_reliability", "fetched_at", "osm_id"], ascending=[False, False, True]).drop_duplicates("osm_id", keep="first").reset_index(drop=True)
    canonical, merge_log = canonicalize_candidates(combined)
    # Preserve the tier from the surviving source row.
    canonical["coverage_tier"] = canonical["municipality"].map(tiers).astype(int)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    canonical.to_csv(snapshot_path, index=False, lineterminator="\n")
    merge_path = args.output_dir / f"dedupe_log_{args.date}.csv"
    merge_log.to_csv(merge_path, index=False, lineterminator="\n")
    receipt = {
        "snapshot_date": args.date,
        "inputs": input_receipts,
        "input_rows": int(sum(record["rows"] for record in input_receipts)),
        "exact_osm_duplicates_removed": exact_duplicates,
        "deterministic_business_merges": int(len(merge_log)),
        "output_rows": int(len(canonical)),
        "municipality_counts": {str(k): int(v) for k, v in canonical["municipality"].value_counts().sort_index().items()},
        "tier_counts": {str(k): int(v) for k, v in canonical["coverage_tier"].value_counts().sort_index().items()},
        "snapshot_path": str(snapshot_path),
        "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        "dedupe_log": str(merge_path),
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
