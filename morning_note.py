#!/usr/bin/env python3
"""Generate a one-page territory brief from measured market-change deltas."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from engine import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = load_config(args.config)
    output_dir = Path("outputs") / str(config["date"])
    changes = pd.read_csv(output_dir / "market_changes.csv")
    assignments = pd.read_csv(output_dir / "territory_assignments.csv")
    destination = args.output or output_dir / "morning_note.md"
    lines = [f"# Territory Morning Note - {config['date']}", "", "All changes below are measured from accepted snapshots; zero means no flag, not proof of no market activity.", ""]
    for rep, group in assignments.groupby("territory_representative", sort=True):
        municipalities = sorted(group["municipality"].astype(str).unique())
        local = changes[changes.get("municipality", pd.Series("", index=changes.index)).astype(str).isin(municipalities)] if not changes.empty else changes
        lines.extend([
            f"## {rep}", "",
            f"- Assigned candidates: {group['osm_id'].nunique()} across {', '.join(municipalities)}.",
            f"- Market-change rows in assigned municipalities: {len(local)}.",
            f"- Priority action: work the numbered route first; verify every flagged change against its cited source before using it in a conversation.",
            "",
        ])
    destination.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"morning_note={destination} reps={assignments['territory_representative'].nunique()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
