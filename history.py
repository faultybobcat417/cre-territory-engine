#!/usr/bin/env python3
"""Append the scored candidate universe to the local historical SQLite moat."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

from engine import load_config


SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS universe_history (
  run_date TEXT NOT NULL,
  osm_id TEXT NOT NULL,
  name TEXT NOT NULL,
  municipality TEXT NOT NULL,
  category TEXT NOT NULL,
  priority_score REAL NOT NULL,
  risk_adjusted_score REAL NOT NULL,
  confidence_score REAL NOT NULL,
  recommended_engine TEXT NOT NULL,
  in_route INTEGER NOT NULL CHECK(in_route IN (0,1)),
  source_url TEXT NOT NULL,
  snapshot_sha256 TEXT NOT NULL,
  config_sha256 TEXT NOT NULL,
  PRIMARY KEY (run_date, osm_id)
);
CREATE INDEX IF NOT EXISTS idx_universe_osm_date ON universe_history(osm_id, run_date);
CREATE INDEX IF NOT EXISTS idx_universe_city_date ON universe_history(municipality, run_date);
CREATE TABLE IF NOT EXISTS run_history (
  run_date TEXT PRIMARY KEY,
  generated_at TEXT NOT NULL,
  candidate_rows INTEGER NOT NULL,
  route_rows INTEGER NOT NULL,
  snapshot_sha256 TEXT NOT NULL,
  config_sha256 TEXT NOT NULL
);
"""


def write_history(config_path: str, database: Path) -> dict:
    config = load_config(config_path)
    output_dir = Path("outputs") / str(config["date"])
    candidates = pd.read_csv(output_dir / "candidates.csv", keep_default_na=False)
    manifest = json.loads((output_dir / "run_manifest.json").read_text(encoding="utf-8"))
    database.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database) as connection:
        connection.executescript(SCHEMA)
        run_date = str(config["date"])
        same_date_ids = {
            row[0]
            for row in connection.execute(
                "SELECT osm_id FROM universe_history WHERE run_date = ?", (run_date,)
            ).fetchall()
        }
        previous_dates = [row[0] for row in connection.execute("SELECT run_date FROM run_history WHERE run_date < ? ORDER BY run_date DESC", (str(config["date"]),)).fetchall()]
        comparison_date = None
        previous_ids = same_date_ids
        if same_date_ids:
            comparison_date = run_date
        elif previous_dates:
            comparison_date = previous_dates[0]
            previous_ids = {row[0] for row in connection.execute("SELECT osm_id FROM universe_history WHERE run_date = ?", (previous_dates[0],)).fetchall()}
        current_ids = set(candidates["osm_id"].astype(str))
        rows = [
            (
                str(config["date"]), str(row.osm_id), str(row.name), str(row.municipality), str(row.category),
                float(row.priority_score), float(row.risk_adjusted_score), float(row.confidence_score),
                str(row.recommended_engine), int(str(row.IN_ROUTE).casefold() in {"true", "1"}), str(row.source_url),
                manifest["snapshot_sha256"], manifest["config_sha256"],
            )
            for row in candidates.itertuples(index=False)
        ]
        connection.executemany(
            "INSERT OR REPLACE INTO universe_history VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        connection.execute(
            "INSERT OR REPLACE INTO run_history VALUES (?,?,?,?,?,?)",
            (str(config["date"]), manifest["generated_at"], len(candidates), 10, manifest["snapshot_sha256"], manifest["config_sha256"]),
        )
        connection.commit()
    return {
        "run_date": str(config["date"]),
        "database": str(database),
        "candidate_rows_written": int(len(candidates)),
        "new_candidates_vs_previous_run": int(len(current_ids - previous_ids)) if comparison_date else int(len(current_ids)),
        "closures_flagged_vs_previous_run": int(len(previous_ids - current_ids)) if comparison_date else 0,
        "previous_run_date": comparison_date,
        "database_bytes": database.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--database", type=Path, default=Path("data/master_universe.sqlite"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    receipt = write_history(args.config, args.database)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
