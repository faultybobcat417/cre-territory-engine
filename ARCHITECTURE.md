# Architecture

```mermaid
flowchart LR
    A["Online maintenance: Overpass mirrors"] --> B["Validated dated OSM snapshot"]
    A --> C["Validated major-road snapshot"]
    D["Operator config.yaml"] --> E["Offline feature generation"]
    B --> E
    C --> E
    F["Local feedback_log.csv"] --> E
    E --> G["Five opportunity-engine scores"]
    G --> H["Confidence and filters"]
    H --> I["Deterministic territory clustering"]
    I --> J["Nearest-neighbour + 2-opt route"]
    J --> K["CSV + XLSX ROUTE/FEEDBACK"]
    J --> L["Self-contained Folium HTML map"]
    J --> M["Run manifest + audit candidates"]
    K --> N["Rep field outcomes"]
    N --> F
    F --> O["Minimum-n Beta shrinkage + clamp"]
    O --> P["update_log.jsonl monitoring"]
    O --> G
    M --> Q["Four-baseline SIMULATED validation"]
```

## Components

- `fetch_data.py`: online-only collection, mirror fallback, exact municipal boundaries, taxonomy, address construction, verification receipts, snapshot copy.
- `engine.py`: local data load, BallTree features, freshness, feedback adjustments, opportunity objective, confidence, filters, clustering, routing, CSV/map/manifest generation.
- `run.py`: single entry point and workbook orchestration.
- `build_workbook.mjs`: Google Sheets-ready workbook generation with the bundled spreadsheet runtime.
- `feedback.py`: interactive/command-line outcome capture and guarded update audit.
- `validate.py`: same-snapshot simulated comparison against four baselines.
- `verify_outputs.py` and `tests/test_engine.py`: structural and behavioural acceptance checks.

All daily dependencies are files inside the project. Network access is restricted to deliberate source refresh. Reproducibility is defined by snapshot bytes, configuration bytes, feedback bytes, and seed; their identifiers are captured in the manifest.

## Production evolution

A production version should add role-based access, geocoded licensed listings/permits/business licences, real road-network travel time, rep capacity/calendar integration, exposure logging, feedback quality monitoring, and a model registry. A supervised model should not be trained until labels distinguish no visit, no contact, no current need, qualified need, appointment, lead, and realized mandate without leakage.
