# Disclosures

- "All Southern Ontario" means the prompt's configured 19-municipality tiers, not every settlement or every unregistered business.
- Toronto client names/phones are excluded; explicit individual-name patterns are excluded from outputs. Automated filters cannot prove every operating name is not a sole proprietor.
- Hamilton's permit table is reachable but its latest issued record is 2023-12-22; it is not labeled current.
- No accepted municipality-level commercial vacancy series was established. Neutral context is missing evidence, not a measurement.
- Risk-adjusted scores are heuristics. Calibration, attribution, conversion lift, and revenue impact remain unmeasured until field thresholds.
- OSM recency, density, chain repetition, corridor access, and anchors are proxies, not proof of intent, vacancy, lease timing, ownership, or transaction.

## Real

- 8,342 named commercial OSM records fetched live on 2026-07-18: 5,794 Mississauga and 2,548 Brampton.
- 9,806 road-centre records: 4,522 OSM/Brampton and 5,284 City of Mississauga street-centre rows; 2,911 candidates have a street number and street name.
- 24,927 official municipal rows: 16,702 Brampton building permits, 6,000 Mississauga building permits, and 2,225 Mississauga licensed eateries. The independent join matches 5,703 OSM candidates (68.3649%).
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

- No licensed property listings, vacancy, ownership, lease-expiry, macroeconomic, foot-traffic, decision-maker, or live-traffic feed was ingested. Municipal permits and Mississauga eatery licences were ingested; the licence source is stale (last modified 2019) and receives no fresh-licence boost.
- Public business website/phone tags are retained where present; most records still lack one or both, so CRM cells remain blank and `contact_available=false`. No current closure is inferred from a permit status such as Closed or Revoked.
- The offline map has no basemap tiles; embedded vector geometry is the offline equivalent and preserves route/territory geometry, popups, notes, colours, start point, and attribution. The optional online map uses Esri World Imagery and remote Leaflet.draw assets.
- The engine has not been field-tested, backtested, calibrated, or proven to improve sales outcomes.
- v5 covers 11 of the 19 configured municipalities with accepted candidate snapshots. Burlington, Guelph, London, Ajax, Pickering, Whitby, Oshawa, and Peterborough remain zero-count blind spots after documented attempts; adding coverage requires accepted snapshots and local data-quality review.
- With all opportunity families enabled, eligible winners span Buyer (159), Investor (1,515), Leasing — Landlord (300), and Leasing — Tenant (937). The selected route contains Buyer (2), Leasing — Landlord (4), and Leasing — Tenant (4), with category/address concentration guards.

These limits are visible in recommendation warnings, the run manifest, registers, validation statement, and operator guide.

- Market-change output currently has no prior OSM snapshot for added/removed/category-shift comparison. The manifest says `previous_snapshot_available=false`; the 101 current flags are permit-grid spikes, not observed closures.
