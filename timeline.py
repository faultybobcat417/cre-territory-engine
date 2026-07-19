#!/usr/bin/env python3
"""Build a chronological rep/location interaction timeline from feedback."""

from __future__ import annotations

import argparse
from pathlib import Path

from engine import load_config, read_feedback


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", default="")
    parser.add_argument("--osm-id", default="", help="optional exact location filter")
    args = parser.parse_args()
    config = load_config(args.config)
    feedback = read_feedback(config["feedback_path"])
    if args.osm_id:
        feedback = feedback[feedback["osm_id"].astype(str).eq(str(args.osm_id))].copy()
    output = Path(args.output) if args.output else Path("outputs") / str(config["date"]) / "interaction_timeline.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    feedback.sort_values(["recorded_at", "representative", "osm_id"]).to_csv(
        output, index=False, lineterminator="\n"
    )
    print(f"timeline_rows={len(feedback)} output={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
