# Architecture

## v5 data flow

`municipalities.yaml` drives discovery and adapters. Each accepted adapter emits a dated normalized CSV plus JSON receipt. `assemble_universe.py` combines city OSM snapshots, removes exact IDs, performs conservative same-name/address-or-100m dedupe, and emits a merge log. `signals.py` joins expiry, GTFS transit, vacancy state, and chain flags before config-declared families score candidates.

Outputs have three levels: complete scored universe, non-overlapping rep books/manager aggregates, and the routed ten plus INTEL. The workbook consumes CSV contracts; an independent OOXML validator checks every table part. `history.py` appends by run date to SQLite. Health, calibration, attribution, privacy, and compliance remain separate fail-loud gates.

```mermaid
flowchart LR
    A["Online maintenance: Overpass + municipal portals"] --> B["Validated dated OSM snapshot"]
    A --> C["Dated municipal + road receipts"]
    D["Operator config.yaml"] --> E["Offline feature generation"]
    B --> E
    C --> E
    F["Local feedback_log.csv"] --> E
    E --> G["Six score families × five engines"]
    G --> H["Confidence and filters"]
    H --> I["Deterministic territory clustering"]
    I --> J["Nearest-neighbour + 2-opt route"]
    J --> K["CSV + 5-sheet XLSX + CRM export"]
    J --> L["Offline vector + online satellite/draw maps"]
    J --> M["Manifest + audit + schedule/ICS/week/territories"]
    K --> N["Rep field outcomes"]
    N --> F
    F --> O["Minimum-n Beta shrinkage + clamp"]
    O --> P["update_log.jsonl monitoring"]
    O --> G
    M --> Q["Four-baseline SIMULATED validation"]
```

## Components

- `fetch_data.py`: online-only collection, mirror fallback, exact municipal boundaries, taxonomy, address construction, verification receipts, snapshot copy.
- `fetch_v3_data.py`: dated official municipal permit/licence and Mississauga road acquisition with receipts; never writes the committed demo snapshot.
- `engine.py`: local joins, BallTree features, freshness, six-family scoring, anomaly-safe adaptation, concentration guards, clustering, routing, maps, audit, and manifest.
- `market_change.py`: previous/current location deltas, clusters, and permit-spike detection.
- `operations.py`: ETA/lunch schedules, ICS, week plans, representative territories, GeoJSON, and CRM export.
- `run.py`: single entry point and workbook orchestration.
- `build_workbook.mjs`: Google Sheets-ready workbook generation with the bundled spreadsheet runtime.
- `feedback.py`, `quick_log.py`, `timeline.py`, and `notes.py`: capture, quarantine/review, fast field logging, history, and location notes.
- `gspread_sync.py`: optional explicit Google Sheets sync; imports `gspread` only when invoked and skips safely without credentials/dependency.
- `validate.py`: same-snapshot simulated comparison against four baselines.
- `verify_outputs.py` and `tests/test_engine.py`: structural and behavioural acceptance checks.

All daily dependencies are files inside the project. Network access is restricted to deliberate source refresh. Reproducibility is defined by snapshot bytes, configuration bytes, feedback bytes, and seed; their identifiers are captured in the manifest.

## Production evolution

A production version should add role-based access, geocoded licensed listings/permits/business licences, real road-network travel time, rep capacity/calendar integration, exposure logging, feedback quality monitoring, and a model registry. A supervised model should not be trained until labels distinguish no visit, no contact, no current need, qualified need, appointment, lead, and realized mandate without leakage.
