# Adaptive CRE Territory & Prospect Prioritization Engine

## v5 scope

v5 adds tiered Southern Ontario source adapters and discovery receipts, deterministic boundary dedupe, category harmonization, official GTFS transit access, field-only lease-expiry timing, chain playbooks, risk-adjusted ranking, model-stage gates, non-overlapping rep books, manager rollups, a full CANDIDATES universe, business-specific INTEL, follow-up priority, SQLite history, health monitoring, and compliance/privacy gates.

The committed demo remains Mississauga/Brampton for reproducible offline use. Municipality coverage and missing dataset classes are published in `data/coverage_matrix.csv`, never implied.

Explicit v5 non-goals/roadmap: production authentication/SSO, native mobile, two-way CRM synchronization, and paid/licensed CoStar, LoopNet, MPAC, or Teranet data.

Model status is `PRIORS_ONLY` until at least 200 real, visited, non-quarantined outcomes permit calibration. Simulated rows cannot cross the gate.

This local prototype converts a committed snapshot of 8,342 real OpenStreetMap commercial locations in Mississauga and Brampton into one practical, routed list of exactly 10 field visits. It independently joins 24,927 municipal permit/licence records and uses 9,806 road-centre records (4,522 OSM/Brampton plus 5,284 City of Mississauga). The ranker uses six configured score families: fit, intent, reachability, timing, mandate value, and cost. It does not use a language model to rank prospects.

## Setup and daily run

Python 3.11–3.13 is supported. In this Codex desktop workspace, `setup.sh` prefers the tested bundled Python 3.12 runtime and links the bundled spreadsheet runtime.

```bash
./setup.sh
.venv/bin/python run.py --config config.yaml
.venv/bin/python run.py --config config_v5.yaml
./daily_update.sh config_v5.yaml
```

`config.yaml` is the reproducible offline demo. `config_v5.yaml` is the receipted 19-municipality assignment configuration. `daily_update.sh` verifies or creates immutable dated source snapshots, scores, publishes, writes history/diffs, and health-checks the run. Existing same-date snapshots are hash-verified and never overwritten.

## Outputs

Each run writes `outputs/YYYY-MM-DD/`:

- `daily_list.xlsx`: formatted `ROUTE`, `SCHEDULE`, `WEEK_PLAN`, `LEADS`, `CANDIDATES`, `INTEL`, and `FEEDBACK` tabs.
- `daily_list.csv`: exactly 10 rows and all 15 required representative-facing fields.
- `daily_map.html`: a self-contained vector route/territory view with no online runtime or tile service.
- `daily_map_online.html`: optional Esri World Imagery plus Leaflet.draw polygon create/edit/import/export and browser-local notes.
- `day_schedule.csv` and `daily_route.ics`: ETA/lunch-aware schedule and calendar import.
- `week_plan.csv`: five business days × 10 stops; eligible missed visits resurface.
- `territories.geojson` and `territory_assignments.csv`: deterministic, balanced two-rep territories.
- `rep_daily_routes.csv`: exactly 10 collision-free ranked daily picks for each prototype rep.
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

The demo path never touches the network. The v5 daily wrapper calls the idempotent refresh orchestrator; an existing dated snapshot is hash-verified, while a missing date fetches the accepted Toronto, Hamilton, and GTFS sources before publishing:

```bash
.venv/bin/python refresh_sources.py --config config_v5.yaml
```

Municipality OSM acquisition remains an explicit maintenance operation because public Overpass capacity is variable. `fetch_osm_city.py` tries three mirrors, rejects invalid/empty outputs, and never invents fallback rows. A failed refresh stops or reuses only a separately verified prior snapshot with its original date; it is never copied forward as fresh.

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
