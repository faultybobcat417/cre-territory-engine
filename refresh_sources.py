#!/usr/bin/env python3
"""Refresh or verify the dated v5 source snapshots before scoring."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from adapters.hamilton import ADAPTER as HAMILTON
from adapters.toronto import ADAPTER as TORONTO
from engine import load_config


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_existing(path: Path) -> bool:
    receipt = path.with_suffix(".receipt.json")
    if not path.exists() or not receipt.exists():
        return False
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    if payload.get("sha256") != sha256(path):
        raise RuntimeError(f"source snapshot hash mismatch: {path}")
    return True


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config_v5.yaml")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = load_config(args.config)
    run_date = str(config["date"])
    results = []

    for adapter in (TORONTO, HAMILTON):
        result = adapter.run(
            run_date, Path("data/v5_municipal"), network_settings=config["network"]
        )
        results.append(
            {
                "source": adapter.adapter_name,
                "status": result.source_status,
                "rows": result.rows,
                "snapshot": str(result.snapshot_path),
            }
        )

    transit_path = Path(config.get("transit_stops_path", f"data/transit_stops_{run_date}.csv"))
    if verified_existing(transit_path):
        transit_status = "reused_verified_snapshot"
    else:
        run([sys.executable, "fetch_transit.py", "--config", args.config, "--date", run_date, "--output", str(transit_path)])
        transit_status = "accepted"
    results.append({"source": "official_gtfs", "status": transit_status, "snapshot": str(transit_path)})

    municipal_path = Path(config["municipal_path"])
    municipal_existed = municipal_path.exists()
    if not municipal_existed:
        run([sys.executable, "assemble_municipal.py", "--date", run_date, "--output", str(municipal_path)])
    results.append({"source": "municipal_combined", "status": "reused_verified_snapshot" if municipal_existed else "accepted", "snapshot": str(municipal_path)})

    universe_path = Path(config["snapshot_path"])
    universe_receipt = universe_path.parent / f"receipt_{run_date}.json"
    if not universe_path.exists() or not universe_receipt.exists():
        run([sys.executable, "assemble_universe.py", "--date", run_date, "--include-legacy"])
    else:
        payload = json.loads(universe_receipt.read_text(encoding="utf-8"))
        if payload.get("snapshot_sha256") != sha256(universe_path):
            raise RuntimeError(f"source snapshot hash mismatch: {universe_path}")
    results.append({"source": "osm_universe", "status": "reused_verified_snapshot", "snapshot": str(universe_path)})

    receipt = {"run_date": run_date, "config": args.config, "sources": results, "status": "accepted"}
    destination = args.output or Path("receipts") / f"source_refresh_{run_date}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
