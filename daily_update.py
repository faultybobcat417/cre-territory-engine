#!/usr/bin/env python3
"""Publish health, history, and what-changed receipts for a completed daily run."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from engine import load_config
from history import write_history


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--database", type=Path, default=Path("data/master_universe.sqlite"))
    args = parser.parse_args()
    started = time.perf_counter()
    config = load_config(args.config)
    output_dir = Path("outputs") / str(config["date"])
    manifest = json.loads((output_dir / "run_manifest.json").read_text(encoding="utf-8"))
    history_receipt = write_history(args.config, args.database)
    run_date = str(config["date"])
    source_rows = []
    for name, receipt_path in (
        ("Toronto CKAN licences", Path(f"data/v5_municipal/toronto/{run_date}/receipt.json")),
        ("Hamilton ArcGIS permits", Path(f"data/v5_municipal/hamilton/{run_date}/receipt.json")),
        ("Official GTFS transit", Path(config.get("transit_stops_path", f"data/transit_stops_{run_date}.csv")).with_suffix(".receipt.json")),
    ):
        if receipt_path.exists():
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            source_rows.append({"name": name, "required": True, "status": "accepted", "rows": receipt.get("rows", 0), "receipt": str(receipt_path)})
        else:
            source_rows.append({"name": name, "required": True, "status": "missing_receipt", "rows": 0, "receipt": str(receipt_path)})
    storage = {"retention": "keep_all", "database_bytes": args.database.stat().st_size, "output_bytes": sum(path.stat().st_size for path in output_dir.rglob("*") if path.is_file())}
    health = {
        "run_date": str(config["date"]),
        "status": "healthy" if all(row["status"] == "accepted" for row in source_rows) else "failed",
        "sources": source_rows,
        "candidate_rows": manifest["operations"]["full_candidate_universe_rows"],
        "route_rows": 10,
        "duration_seconds": round(time.perf_counter() - started, 6),
        "warnings": manifest.get("degraded_sources", []),
        "fatal_warnings": [],
        "storage": storage,
    }
    (output_dir / "run_health.json").write_text(json.dumps(health, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    digest = {**history_receipt, "market_change_flags": manifest.get("market_change_flags_selected", 0), "health_status": health["status"]}
    (output_dir / "what_changed.json").write_text(json.dumps(digest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(digest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
