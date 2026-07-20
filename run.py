#!/usr/bin/env python3
"""Run the complete offline CRE territory engine from one configuration file."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from engine import EngineError, execute_engine


def resolve_node() -> str:
    candidates = []
    if os.environ.get("CRE_ENGINE_NODE"):
        candidates.append(Path(os.environ["CRE_ENGINE_NODE"]))
    candidates.append(
        Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
    )
    discovered = shutil.which("node")
    if discovered:
        candidates.append(Path(discovered))
    for candidate in candidates:
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise EngineError(
        "Node.js was not found. Run ./setup.sh in the Codex workspace or set CRE_ENGINE_NODE to a Node.js executable."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml", help="operator YAML configuration")
    parser.add_argument(
        "--verify-workbook-dir",
        default="",
        help="optional directory for workbook render checks",
    )
    args = parser.parse_args()
    try:
        result = execute_engine(args.config, write_outputs=True)
        workbook_path = result.output_dir / "daily_list.xlsx"
        node_heap_mb = int(os.environ.get("CRE_ENGINE_NODE_MAX_OLD_SPACE_MB", "4096"))
        if not 512 <= node_heap_mb <= 6144:
            raise EngineError("CRE_ENGINE_NODE_MAX_OLD_SPACE_MB must be between 512 and 6144")
        command = [
            resolve_node(),
            f"--max-old-space-size={node_heap_mb}",
            "--expose-gc",
            str(Path(__file__).with_name("build_workbook.mjs")),
            str(result.output_dir / "daily_list.csv"),
            str(workbook_path),
        ]
        if args.verify_workbook_dir:
            command.append(args.verify_workbook_dir)
        subprocess.run(command, check=True)
        inspection_sidecar = Path(f"{workbook_path}.inspect.ndjson")
        if inspection_sidecar.exists():
            inspection_sidecar.unlink()
    except (EngineError, subprocess.CalledProcessError, OSError) as exc:
        print(f"RUN FAILED: {exc}", file=sys.stderr)
        return 1

    print("RUN COMPLETE")
    print(f"recommendations={len(result.recommendations)} columns={len(result.recommendations.columns)}")
    print(f"snapshot_join_verified={result.manifest['snapshot_join_verified']}/10")
    print(f"output_dir={result.output_dir}")
    print(
        f"estimated_driving_km={result.manifest['route']['estimated_driving_km']:.3f} "
        f"estimated_total_minutes={result.manifest['route']['estimated_total_minutes']:.1f}"
    )
    for filename in (
        "daily_list.csv",
        "daily_list.xlsx",
        "daily_map.html",
        "daily_map_online.html",
        "day_schedule.csv",
        "daily_route.ics",
        "week_plan.csv",
        "territories.geojson",
        "territory_assignments.csv",
        "rep_daily_routes.csv",
        "leads_export.csv",
        "candidates.csv",
        "terminal_candidates.csv",
        "address_quality_report.csv",
        "intel.csv",
        "lease_expiries.csv",
        "manager_rollup.csv",
        "review_queue.csv",
        "interaction_timeline.csv",
        "market_changes.csv",
        "run_manifest.json",
    ):
        print(f"created={result.output_dir / filename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
