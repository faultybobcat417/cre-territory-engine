#!/usr/bin/env python3
"""Probe configured public sources and publish the coverage/discovery matrix."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import yaml


def probe(session: requests.Session, url: str) -> tuple[str, str]:
    try:
        response = session.get(url, timeout=30, stream=True, headers={"User-Agent": "CRE-Territory-Engine/5.0 source discovery"})
        status = f"HTTP {response.status_code}"
        final_url = response.url
        response.close()
        return status, final_url
    except Exception as exc:
        return f"FAILED {type(exc).__name__}: {exc}", url


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=Path("municipalities.yaml"))
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    registry = yaml.safe_load(args.registry.read_text(encoding="utf-8"))
    dataset_classes = registry["dataset_classes"]
    counts: dict[str, int] = {}
    if args.snapshot and args.snapshot.exists():
        snapshot = pd.read_csv(args.snapshot, usecols=["municipality"])
        counts = {str(key): int(value) for key, value in snapshot["municipality"].value_counts().items()}
    session = requests.Session()
    rows: list[dict[str, Any]] = []
    portal_checks: dict[str, tuple[str, str]] = {}
    for city in registry["municipalities"]:
        portal_checks[city["name"]] = probe(session, city["portal_url"])
        sources = city.get("sources") or {}
        for dataset_class in dataset_classes:
            source = sources.get(dataset_class)
            if source:
                status, final_url = probe(session, source["url"])
                rows.append(
                    {
                        "municipality": city["name"],
                        "tier": city["tier"],
                        "dataset_class": dataset_class,
                        "decision": source["verdict"],
                        "url": source["url"],
                        "resolved_url": final_url,
                        "probe": status,
                        "licence_status": source["licence_status"],
                        "format_stability": source["format"],
                        "coverage": source["coverage"],
                        "update_frequency": source["update_frequency"],
                        "reliability_grade": source["reliability_grade"],
                        "candidate_count": counts.get(city["name"], 0),
                    }
                )
            else:
                tier3 = int(city["tier"]) == 3
                rows.append(
                    {
                        "municipality": city["name"],
                        "tier": city["tier"],
                        "dataset_class": dataset_class,
                        "decision": "REJECT-tier3_osm_only" if tier3 else "DEFER-no_bulk_feed_established",
                        "url": city["portal_url"],
                        "resolved_url": portal_checks[city["name"]][1],
                        "probe": portal_checks[city["name"]][0],
                        "licence_status": "not established for a location-level bulk feed",
                        "format_stability": "portal only / no accepted bulk endpoint",
                        "coverage": "blind spot; OSM candidate fallback only",
                        "update_frequency": "unknown",
                        "reliability_grade": "D",
                        "candidate_count": counts.get(city["name"], 0),
                    }
                )
    frame = pd.DataFrame(rows)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = args.output_dir / "coverage_matrix.csv"
    frame.to_csv(matrix_path, index=False, lineterminator="\n")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    lines = [
        "# Source Discovery",
        "",
        f"Generated: {now}",
        "",
        "A successful HTTP probe proves endpoint reachability only; it does not upgrade a DEFER/REJECT decision or establish a licence.",
        "",
        "| Municipality | Tier | Dataset class | Decision | Probe | Format | Coverage | Update | Grade | Candidate count | URL |",
        "|---|---:|---|---|---|---|---|---|---|---:|---|",
    ]
    for row in frame.to_dict(orient="records"):
        lines.append(
            f"| {row['municipality']} | {row['tier']} | {row['dataset_class']} | {row['decision']} | "
            f"{str(row['probe']).replace('|', '/')} | {row['format_stability']} | {str(row['coverage']).replace('|', '/')} | "
            f"{row['update_frequency']} | {row['reliability_grade']} | {row['candidate_count']} | {row['url']} |"
        )
    lines.extend(["", "## External calibration/context sources", "", "| Source | Decision | Licence status | Purpose | Probe | URL |", "|---|---|---|---|---|---|"])
    external_receipts = []
    for source in registry["external_context"]:
        status, final_url = probe(session, source["url"])
        external_receipts.append({**source, "probe": status, "resolved_url": final_url})
        lines.append(f"| {source['name']} | {source['decision']} | {source['licence_status']} | {source['purpose']} | {status} | {source['url']} |")
    discovery_path = args.output_dir / "source_discovery.md"
    discovery_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    receipt = {
        "generated_at": now,
        "municipalities": len(registry["municipalities"]),
        "dataset_classes": len(dataset_classes),
        "rows": len(frame),
        "ingest_rows": int(frame["decision"].eq("INGEST").sum()),
        "portal_checks": {key: {"probe": value[0], "resolved_url": value[1]} for key, value in portal_checks.items()},
        "external_context": external_receipts,
        "matrix_path": str(matrix_path),
        "discovery_path": str(discovery_path),
    }
    (args.output_dir / "source_discovery_receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
