#!/usr/bin/env python3
"""Persist public-location notes by OSM identifier for later map runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("osm_id")
    parser.add_argument("note")
    parser.add_argument("--path", type=Path, default=Path("data/location_notes.json"))
    args = parser.parse_args()
    payload = json.loads(args.path.read_text(encoding="utf-8")) if args.path.exists() else {}
    payload[str(args.osm_id)] = str(args.note)
    args.path.parent.mkdir(parents=True, exist_ok=True)
    args.path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"note_saved={args.osm_id} path={args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
