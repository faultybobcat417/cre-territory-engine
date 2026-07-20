#!/usr/bin/env python3
"""Fetch official GTFS stop locations into a dated, receipted signal snapshot."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from engine import load_config
from network_resilience import ResilientHTTPClient


SOURCES = [
    {
        "municipality": "Mississauga",
        "agency": "MiWay",
        "url": "https://www.miapp.ca/GTFS/google_transit.zip",
        "terms_url": "https://www.mississauga.ca/miway-transit/developer-download/",
    },
    {
        "municipality": "Toronto",
        "agency": "TTC",
        "url": "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/7795b45e-e65a-4465-81fc-c36b9dfff169/resource/cfb6b2b8-6191-41e3-bda1-b175c51148cb/download/opendata_ttc_schedules.zip",
        "terms_url": "https://open.toronto.ca/open-data-licence/",
    },
    {
        "municipality": "Hamilton",
        "agency": "HSR",
        "url": "https://opendata.hamilton.ca/GTFS-Static/google_transit.zip",
        "terms_url": "https://www.hamilton.ca/city-council/data-maps/open-data",
    },
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config_v5.yaml")
    parser.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    parser.add_argument("--output", type=Path, default=Path("data/transit_stops_2026-07-19.csv"))
    args = parser.parse_args()
    config = load_config(args.config)
    receipt_path = args.output.with_suffix(".receipt.json")
    if args.output.exists():
        if not receipt_path.exists():
            raise RuntimeError(f"immutable transit snapshot is missing its receipt: {args.output}")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("sha256") != sha256(args.output):
            raise RuntimeError(f"immutable transit snapshot hash mismatch: {args.output}")
        print(json.dumps({**receipt, "status": "reused_verified_snapshot"}, indent=2, sort_keys=True))
        return 0
    client = ResilientHTTPClient(config["network"])
    rows = []
    attempts = []
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for source in SOURCES:
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            response = client.request(
                "GET",
                source["url"],
                timeout=180,
                headers={"User-Agent": "CRE-Territory-Engine/5.0 GTFS client"},
            )
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                names = {name.casefold(): name for name in archive.namelist()}
                stop_name = names.get("stops.txt") or next((actual for lower, actual in names.items() if lower.endswith("/stops.txt")), None)
                if not stop_name:
                    raise RuntimeError("GTFS ZIP omitted stops.txt")
                stops = pd.read_csv(archive.open(stop_name), dtype=str, keep_default_na=False)
            required = {"stop_id", "stop_name", "stop_lat", "stop_lon"}
            missing = sorted(required.difference(stops.columns))
            if missing:
                raise RuntimeError(f"GTFS stops schema missing {missing}")
            accepted = 0
            for record in stops.to_dict(orient="records"):
                try:
                    lat, lon = float(record["stop_lat"]), float(record["stop_lon"])
                except ValueError:
                    continue
                if not (42.5 <= lat <= 44.5 and -81.5 <= lon <= -78.5):
                    continue
                rows.append(
                    {
                        "stop_key": f"{source['agency']}:{record['stop_id']}",
                        "stop_name": record["stop_name"].strip(),
                        "lat": lat,
                        "lon": lon,
                        "municipality": source["municipality"],
                        "agency": source["agency"],
                        "source_url": source["url"],
                        "terms_url": source["terms_url"],
                        "fetched_at": fetched_at,
                    }
                )
                accepted += 1
            attempts.append(
                {
                    **source,
                    "started_at": started,
                    "status": "accepted",
                    "http_status": response.status_code,
                    "bytes": len(response.content),
                    "last_modified": response.headers.get("Last-Modified", ""),
                    "rows": accepted,
                }
            )
        except Exception as exc:
            attempts.append({**source, "started_at": started, "status": "failed", "rows": 0, "error": f"{type(exc).__name__}: {exc}"})
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise RuntimeError("all official GTFS sources failed; no transit snapshot written")
    frame = frame.drop_duplicates("stop_key").sort_values("stop_key").reset_index(drop=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False, lineterminator="\n")
    receipt = {
        "snapshot_date": args.date,
        "fetched_at": fetched_at,
        "path": str(args.output),
        "sha256": sha256(args.output),
        "rows": int(len(frame)),
        "rows_by_agency": {str(k): int(v) for k, v in frame["agency"].value_counts().sort_index().items()},
        "attempts": attempts,
        "network_receipts": client.receipts,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
