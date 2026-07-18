# Disclosures

## Real

- 8,342 named commercial OSM records fetched live on 2026-07-18: 5,794 Mississauga and 2,548 Brampton.
- 4,522 OSM major-road records and 2,911 candidate records with a street number and street name.
- Every recommendation has a direct OSM record URL and joins by `osm_id` to the committed snapshot.
- Scoring, filtering, clustering, route optimization, workbook/map generation, manifesting, exclusions, feedback capture, and guarded prior updates execute locally.

## Simulated or assumed

- Every validation outcome and pipeline value is `SIMULATED` from configuration parameters.
- Category need, reach, mandate value, urgency, driving multiplier, speed, dwell time, reliability, and all weights are assumptions requiring calibration.
- `SIMULATED_DEMO` feedback exists only in temporary test/demo logs and is not shipped in the default production feedback log.

## Inferred or proxy

- Opportunity type and real-estate intent are inferred; ownership, lease expiry, vacancy, capital, motivation, and decision-maker identity are unknown.
- Commercial density, major-road proximity, property-mix imbalance, anchor proximity, and competitive saturation are proxies.
- OSM element edit time is an unreliable change proxy and may reflect mapping maintenance.
- Route kilometres and minutes are estimates, not road-network or live-traffic measurements.

## Incomplete

- No licensed listings, vacancy, ownership, lease, building-permit, business-licence, macroeconomic, foot-traffic, contact, calendar, CRM, or live traffic feed was ingested.
- The offline map has no basemap tiles; it preserves route geometry, order, popups, colours, start point, and attribution.
- The engine has not been field-tested, backtested, calibrated, or proven to improve sales outcomes.
- Expansion beyond Mississauga and Brampton requires boundary identifiers, new snapshots, and local data-quality review.
- With all opportunity families enabled, every default-run winner is Leasing — Tenant because of the configured priors and the selected industrial/office corridor. This is disclosed concentration, not a forced quota; choosing a specific `opportunity_types` family makes that family's best engine operative and is acceptance-tested.

These limits are visible in recommendation warnings, the run manifest, registers, validation statement, and operator guide.

- Mississauga major-road data: fetch failed across all Overpass mirrors during snapshot build (see data/source_log.md); roads_demo.csv therefore holds Brampton roads only. The corridor-access signal is degraded for Mississauga candidates; it degrades uniformly so ranking order is preserved, but "nearest major road" distances are not meaningful in this snapshot. Fix: re-run fetch_data.py when Overpass is responsive.
