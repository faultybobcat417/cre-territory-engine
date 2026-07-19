#!/usr/bin/env python3
"""Prove required source attribution survives the published artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from engine import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    output = Path("outputs") / str(config["date"])
    offline = (output / "daily_map.html").read_text(encoding="utf-8")
    online = (output / "daily_map_online.html").read_text(encoding="utf-8")
    candidates = pd.read_csv(output / "candidates.csv", dtype=str, keep_default_na=False)
    leads = pd.read_csv(output / "leads_export.csv", dtype=str, keep_default_na=False)
    assert "OpenStreetMap contributors" in offline and "openstreetmap.org/copyright" in offline
    assert "Tiles &copy; Esri" in online and "World_Imagery" in online
    assert candidates["source_url"].str.startswith("https://www.openstreetmap.org/").all()
    assert leads["source_url"].str.startswith("https://www.openstreetmap.org/").all()
    assert Path("COMPLIANCE.md").is_file()
    print(
        f"ATTRIBUTION AUDIT PASSED candidates={len(candidates)} leads={len(leads)} "
        "osm_footer=present esri_online=present source_urls=complete compliance_register=present"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
