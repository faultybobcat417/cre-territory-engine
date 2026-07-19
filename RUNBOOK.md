# v5 Operations Runbook

## Daily

```bash
./daily_update.sh config_v5.yaml
```

This runs source refresh/verification, scoring/publishing, strict artifact verification, the morning note, SQLite history, a what-changed digest, and health. A same-date rerun verifies hashes and does not mutate the immutable snapshots. A missing required source fails before publication.

Online refresh examples:

```bash
.venv/bin/python fetch_transit.py --date YYYY-MM-DD --output data/transit_stops_YYYY-MM-DD.csv
.venv/bin/python -c "from pathlib import Path; from adapters.toronto import ADAPTER; print(ADAPTER.run('YYYY-MM-DD', Path('data/v5_municipal')))"
.venv/bin/python -c "from pathlib import Path; from adapters.hamilton import ADAPTER; print(ADAPTER.run('YYYY-MM-DD', Path('data/v5_municipal')))"
.venv/bin/python fetch_osm_city.py Toronto --date YYYY-MM-DD
```

Set the new date and dated paths in a config derived from `config_v5.yaml` before running. OSM city snapshots are refreshed deliberately, then assembled; they are not silently relabelled by the daily wrapper.

Never overwrite an earlier date. After two failures, keep the last verified snapshot, mark degraded, record attempts, and do not claim freshness.

## Weekly

```bash
.venv/bin/python calibrate.py --config config.yaml
.venv/bin/python attribution.py --config config.yaml
.venv/bin/python validate_weights.py --config config.yaml
.venv/bin/python timeline.py --config config.yaml --osm-id node/123
```

Calibration/attribution remain `INSUFFICIENT_DATA` until gates are met. Weight promotion requires the time-split process in METHODOLOGY and a receipt.

## Failure triage and restore

1. Run `health.py` on the run receipt.
2. Distinguish HTTP failure, schema change, zero rows, bounds failure, licence ambiguity, and stale-but-reachable data.
3. For schema changes stop ingestion; for transient errors retry one fallback; for licence ambiguity DEFER.
4. Point config to the last verified immutable snapshot and expose age. Never copy it under a new date.
5. Re-run demo, workbook XML, attribution, and privacy gates.

## IT handoff

- Python 3.12 venv, pinned requirements, and bundled Node available.
- Write access to `data/`, `outputs/`, and `output/pdf/`.
- SQLite/WAL included in consistent backups.
- Scheduler outbound HTTPS limited to registered public sources.
- Auth, CRM writeback, paid credentials, and personal-data storage are not part of v5.
