# Adaptive CRE Territory & Prospect Prioritization Engine

This local prototype converts a committed snapshot of 8,342 real OpenStreetMap commercial locations in Mississauga and Brampton into one practical, routed list of exactly 10 field visits. It independently joins 24,927 municipal permit/licence records and uses 9,806 road-centre records (4,522 OSM/Brampton plus 5,284 City of Mississauga). The ranker uses six configured score families: fit, intent, reachability, timing, mandate value, and cost. It does not use a language model to rank prospects.

## Setup and daily run

Python 3.11–3.13 is supported. In this Codex desktop workspace, `setup.sh` prefers the tested bundled Python 3.12 runtime and links the bundled spreadsheet runtime.

```bash
./setup.sh
.venv/bin/python run.py --config config.yaml
```

Those are the only setup/run commands. The daily run is offline: it reads the committed OSM snapshot, dated municipal/road files, location notes, and local feedback log. Edit the operator section of `config.yaml` before a live day.

## Outputs

Each run writes `outputs/YYYY-MM-DD/`:

- `daily_list.xlsx`: formatted `ROUTE`, `SCHEDULE`, `WEEK_PLAN`, `LEADS`, and `FEEDBACK` tabs.
- `daily_list.csv`: exactly 10 rows and all 15 required representative-facing fields.
- `daily_map.html`: a self-contained vector route/territory view with no online runtime or tile service.
- `daily_map_online.html`: optional Esri World Imagery plus Leaflet.draw polygon create/edit/import/export and browser-local notes.
- `day_schedule.csv` and `daily_route.ics`: ETA/lunch-aware schedule and calendar import.
- `week_plan.csv`: five business days × 10 stops; eligible missed visits resurface.
- `territories.geojson` and `territory_assignments.csv`: deterministic, balanced two-rep territories.
- `leads_export.csv`: common CRM fields; unavailable website/phone values stay blank.
- `interaction_timeline.csv` and `market_changes.csv`: feedback history and detected change evidence.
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

The OSM fetcher tries three Overpass mirrors, requires at least 500 valid rows and both municipalities, and rejects null names, duplicate identifiers, and coordinates outside Southern Ontario. Future snapshots retain public website/phone/email/opening-hours tags and explicit OSM disused/vacant evidence; absence never becomes a closure claim. `fetch_v3_data.py` separately stages dated municipal and Mississauga-road files and receipts. Neither maintenance fetcher fabricates fallback rows. The v3 municipal fetch never modifies `data/snapshot_demo.csv`.

## Feedback

After a real field day, run:

```bash
.venv/bin/python feedback.py --config config.yaml
```

The guided prompts append outcomes to `data/feedback_log.csv`. Learning activates only after the configured minimum number of visited records for a category×engine pair, uses Beta-style shrinkage, and clamps the maximum prior movement. See `OPERATOR_GUIDE.md` before importing feedback collected in the workbook.

For a two-argument field shortcut, run `.venv/bin/python quick_log.py <route-position> <outcome>`. Suspicious submissions are retained but quarantined for manager review and excluded from learning.

## Validation and tests

```bash
.venv/bin/python validate.py --config config.yaml
.venv/bin/python -m unittest -v tests/test_engine.py
```

Validation results are simulated expectations under disclosed assumptions, not measured sales performance and not a historical backtest. No paid service, login, API key, or Google account is required.
