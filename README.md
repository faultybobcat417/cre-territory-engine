# Adaptive CRE Territory & Prospect Prioritization Engine

This local prototype converts a committed snapshot of 8,342 real OpenStreetMap commercial locations in Mississauga and Brampton into one practical, routed list of exactly 10 field visits. The evidence-based ranker uses configured category priors, commercial density, mapped road and anchor proximity, local category mix, source freshness, confidence, expected mandate value, and travel penalty. It does not use a language model to rank prospects.

## Setup and daily run

Python 3.11+ is required. In this Codex desktop workspace, `setup.sh` selects the bundled Python 3.12 runtime when the system Python is older and links the bundled spreadsheet runtime.

```bash
./setup.sh
.venv/bin/python run.py --config config.yaml
```

Those are the only setup/run commands. The daily run is offline: it reads `data/snapshot_demo.csv`, `data/roads_demo.csv`, and the local feedback log. Edit the top operator section of `config.yaml` before a live day.

## Outputs

Each run writes `outputs/YYYY-MM-DD/`:

- `daily_list.xlsx`: `ROUTE` and `FEEDBACK` tabs, formatted for Excel or Google Sheets import.
- `daily_list.csv`: exactly 10 rows and all 15 required representative-facing fields.
- `daily_map.html`: a self-contained Folium route geometry view with numbered, colour-coded markers; no online basemap or runtime assets are required.
- `run_manifest.json`: reproducibility hashes, seed, stage counts, route totals, degraded sources, and selected OSM identifiers.
- `audit_candidates.csv`: internal numeric evidence used for feedback and verification.
- `validation_results.csv`: created by `validate.py`; every outcome in it is explicitly `SIMULATED`.

## Verification and full demo

```bash
./demo.sh
```

That script reruns the engine, checks the artifacts and snapshot joins, demonstrates a radius change in a temporary configuration, demonstrates guarded feedback in temporary logs, and runs the four-baseline comparison. It makes no network request and does not alter the default feedback log during the two temporary demonstrations.

## Live data refresh

The shipped daily path never touches the network. When an authorized operator deliberately wants a new source snapshot and internet access is available:

```bash
.venv/bin/python fetch_data.py
```

The fetcher tries the three configured Overpass mirrors in order, requires at least 500 valid rows, requires both requested municipalities, rejects null names, duplicate OSM identifiers, and coordinates outside Southern Ontario, then copies the verified result to `data/snapshot_demo.csv`. If every real source fails, it exits nonzero without creating invented data.

## Feedback

After a real field day, run:

```bash
.venv/bin/python feedback.py --config config.yaml
```

The guided prompts append outcomes to `data/feedback_log.csv`. Learning activates only after the configured minimum number of visited records for a category×engine pair, uses Beta-style shrinkage, and clamps the maximum prior movement. See `OPERATOR_GUIDE.md` before importing feedback collected in the workbook.

## Validation and tests

```bash
.venv/bin/python validate.py --config config.yaml
.venv/bin/python -m unittest -v tests/test_engine.py
```

Validation results are simulated expectations under disclosed assumptions, not measured sales performance and not a historical backtest. No paid service, login, API key, or Google account is required.
