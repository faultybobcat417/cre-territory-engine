#!/usr/bin/env python3
"""Combine accepted municipal adapters into the normalized engine signal file."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default="2026-07-19")
    parser.add_argument("--output", type=Path, default=Path("data/v5_municipal_all_2026-07-19.csv"))
    args = parser.parse_args()
    receipt_path = args.output.with_suffix(".receipt.json")
    if args.output.exists():
        if not receipt_path.exists():
            raise RuntimeError(f"immutable municipal snapshot is missing its receipt: {args.output}")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("sha256") != hashlib.sha256(args.output.read_bytes()).hexdigest():
            raise RuntimeError(f"immutable municipal snapshot hash mismatch: {args.output}")
        print(json.dumps({**receipt, "status": "reused_verified_snapshot"}, indent=2, sort_keys=True))
        return 0
    paths = [
        Path("data/municipal_2026-07-19.csv"),
        Path(f"data/v5_municipal/toronto/{args.date}/municipal.csv"),
        Path(f"data/v5_municipal/hamilton/{args.date}/municipal.csv"),
    ]
    frames = []
    inputs = []
    for path in paths:
        if not path.exists():
            continue
        frame = pd.read_csv(path, low_memory=False)
        for column, default in {
            "canonical_category": "other_commercial",
            "privacy_status": "no_person_fields_ingested",
            "is_closed_signal": "false",
        }.items():
            if column not in frame:
                frame[column] = default
        frames.append(frame)
        inputs.append({"path": str(path), "rows": len(frame), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    if not frames:
        raise RuntimeError("no accepted municipal snapshots found")
    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined = combined.sort_values(["municipality", "record_type", "municipal_id"]).drop_duplicates("municipal_id", keep="last")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(args.output, index=False, lineterminator="\n")
    receipt = {
        "snapshot_date": args.date,
        "inputs": inputs,
        "rows": int(len(combined)),
        "municipality_counts": {str(k): int(v) for k, v in combined["municipality"].value_counts().sort_index().items()},
        "record_type_counts": {str(k): int(v) for k, v in combined["record_type"].value_counts().sort_index().items()},
        "output": str(args.output),
        "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
