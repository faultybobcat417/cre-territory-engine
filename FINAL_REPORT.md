# CRE Territory Intelligence v5 — Final Report

## 1. Real, simulated, assumed, and incomplete

- **Real:** 34,548 deduplicated public business locations; 106,231 normalized municipal records; 15,768 official GTFS stops; source URLs, dates, hashes, failed attempts, and licences/terms retained in receipts.
- **Real system behaviour:** deterministic scoring, six metric families, five opportunity engines, privacy filtering, clustering/routing, two-rep collision-free assignment, follow-up ordering, workbook/map/PDF publication, history, health, and attribution checks.
- **Simulated:** the baseline strategy comparison and any `SIMULATED_DEMO` feedback. These rows are visibly labelled and cannot cross the model gate.
- **Assumed:** category priors, weights, value/cycle assumptions, routing speed/dwell time, and the displayed Sharpe-style secondary score. These are not calibrated transaction probabilities.
- **Incomplete:** no real field outcomes, accepted commercial vacancy series, paid ownership/listing data, decision-maker identities, lease expiries, or live road-network traffic. Eight configured municipalities have zero candidate coverage after documented attempts.

## 2. Coverage matrix summary

The discovery matrix has 19 municipalities × 7 dataset classes (133 rows). The canonical business universe covers 11 municipalities:

| Tier | Canonical candidates | Covered municipalities |
|---|---:|---|
| 1 | 30,361 | Mississauga, Brampton, Toronto, Hamilton, Vaughan, Markham |
| 2 | 3,081 | Oakville, Kitchener, Waterloo |
| 3 | 1,106 | Niagara Falls, Barrie |

Zero-count blind spots: Burlington, Guelph, London, Ajax, Pickering, Whitby, Oshawa, and Peterborough. Toronto and Hamilton have accepted official municipal adapters. Vaughan/Markham and the accepted Tier 2/3 cities use OSM candidate snapshots; discovery verdicts do not overstate portal reachability as ingestion.

## 3. Funnel statistics

| Stage | Count |
|---|---:|
| Canonical source universe | 34,548 |
| Business-entity/privacy-filtered scored universe | 34,173 |
| Operationally eligible after status/address/radius/confidence/exclusions | 18,405 |
| Configured field route | 10 |
| Prototype rep books | 25 each, zero overlap |
| Prototype daily picks | 10 each, zero overlap |

There are no genuine funnel outcomes yet: visited, decision-maker, conversation, appointment, lead, and mandate counts remain zero. Calibration, attribution, and challenger training therefore report `INSUFFICIENT_DATA` / `PRIORS_ONLY`.

## 4. Receipts index

- `receipts/STEP0.md`: v3 integration, workbook root cause, baseline and manual Excel receipt.
- `data/v5_universe/receipt_2026-07-19.json`: source inputs, hashes, dedupe, city/tier counts.
- `data/source_discovery_receipt.json` and `data/coverage_matrix.csv`: 19-city discovery/coverage evidence.
- `receipts/source_refresh_2026-07-19.json`: immutable refresh/reuse status.
- `receipts/performance_v5.json`: full scoring benchmark versus five-minute limit.
- `receipts/two_run_diff_2026-07-19.json`: first/second history diff.
- `receipts/killed_source_health_result.json`: required-source failure exits nonzero.
- `receipts/weight_validation.json` and `receipts/flywheel_stage.json`: governance gates.
- `receipts/cleanroom_2026-07-19.md`: fresh-venv setup and demo.
- `outputs/2026-07-19/run_manifest.json`, `run_health.json`, and `what_changed.json`: production run evidence.

## 5. Compliance summary

Only public municipal/open-data and OpenStreetMap sources are used. Paid/paywalled CoStar, LoopNet, MPAC, and Teranet extraction is deferred. Toronto client names and phones are excluded at ingestion; explicit person-name patterns are excluded before scoring/export. The production privacy audit found zero person-pattern or forbidden-column hits. OSM and online imagery attribution are present and source URLs are retained row-wise. See `COMPLIANCE.md`.

## 6. Operations commands

Daily production-style run:

```bash
./setup.sh
./daily_update.sh config_v5.yaml
```

Offline reproducible demo:

```bash
./demo.sh
```

Weekly governance:

```bash
.venv/bin/python calibrate.py --config config_v5.yaml
.venv/bin/python attribution.py --config config_v5.yaml
.venv/bin/python validate_weights.py --config config_v5.yaml
```

## 7. Known limitations and v6 roadmap

Priorities for v6 are accepted municipality-level vacancy context, additional lawful Tier 2/3 adapters, time-based calibration after ≥200 real outcomes, lease-expiry capture adoption, network routing/traffic, production authentication, and approved two-way CRM synchronization. Paid data remains out of scope until separately licensed.

## 8. File tree

```text
adapters/                 municipality contracts and accepted adapters
data/                     immutable source snapshots, receipts, coverage, history
outputs/2026-07-19/       workbook, maps, CSVs, manifests, health, notes
output/pdf/               visually verified printable route PDF
receipts/                 acceptance, performance, clean-room, health evidence
tests/                    legacy and v5 behavioural/OOXML/privacy tests
weights/                  versioned incumbent/challenger governance
config_v5.yaml            19-municipality assignment configuration
engine.py                 scoring, filtering, selection, publication orchestration
daily_update.sh           refresh → score → verify → note → history → health
COMPLIANCE.md              licence/attribution register
RUNBOOK.md                 daily/weekly triage and restore operations
```
