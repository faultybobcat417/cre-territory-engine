# Data and Source Register

## v5 accepted sources

- Toronto MLS Business Licences and Permits: 2026-07-18 current CKAN resource; active records only; client/phone fields excluded. Receipt: `data/v5_municipal/toronto/2026-07-19/`.
- Hamilton Building and Demolition Permits: official OpenHamilton table; receipt exposes its actual latest issue date, 2023-12-22.
- MiWay, TTC, and HSR GTFS: 15,768 deduplicated official stops in `data/transit_stops_2026-07-19.csv`, with agency/HTTP receipt.
- OSM municipality snapshots: exact Wikidata identities where established, dated CSV/SHA receipts, ODbL attribution, no synthetic fallback.
- `data/source_discovery.md` and `data/coverage_matrix.csv`: 19 municipalities x 7 classes. HTTP reachability never promotes DEFER.

The assembled v5 snapshot contains 34,548 canonical businesses across 11 municipalities: Tier 1 30,361; Tier 2 3,081; Tier 3 1,106. Candidate counts by city and all input hashes are in `data/v5_universe/receipt_2026-07-19.json`. The other eight configured municipalities remain explicit zero-count blind spots, not inferred coverage.

`data/vacancy_context.csv` contains only `UNAVAILABLE_NEUTRAL`. Its 0.50 is a missing-evidence neutral, not a measured rate.

| Source | Contribution | Refresh | Coverage | Reliability and limitations | Licence/access | Failure behaviour |
|---|---|---|---|---|---|---|
| OpenStreetMap via Overpass | Named commercial POIs, categories, coordinates, address tags, OSM identifiers, edit timestamps, anchors | Online maintenance refresh; offline daily snapshot | 5,794 Mississauga + 2,548 Brampton records fetched 2026-07-18 | Broad public coverage; volunteer-maintained; addresses and classification vary; no ownership, lease, vacancy, financial, or decision-maker facts; edit timestamp is not a business event | ODbL; data © OpenStreetMap contributors; source URL retained per row | Three mirrors tried in order. A refresh is rejected below 500 rows, when either requested municipality is empty, or on identity/coordinate checks. Existing verified demo snapshot remains the offline fallback. |
| OpenStreetMap major-road ways via Overpass | 4,522 named motorway/trunk/primary/secondary way centres for a road-access proxy | With source refresh | Brampton in the committed road file | Way-centre distance is not driveway access or travel time | ODbL; same attribution | City road source below covers Mississauga; missing paths are recorded and ranking continues. |
| City of Mississauga Street Centrelines | 5,284 filtered highway/major/minor/ramp centre points | Dated maintenance refresh | Mississauga | Centre points approximate corridor proximity, not route time | City open-data terms; official ArcGIS URL in receipt | Missing file is declared degraded; no invented roads. |
| City of Mississauga Issued Building Permits | 6,000 issued permit rows since 2025-01-01 | Dated maintenance refresh | Mississauga | Proximity does not identify the applicant; status is permit status, never business closure | City terms; official ArcGIS service | Retry/pagination validation; rejected fetches never replace accepted files. |
| City of Brampton Building Permits | 16,702 rows since 2025-01-01 | Dated maintenance refresh | Brampton | Official GeoHub cached CSV used after production REST timeouts; same proximity limitation | City GeoHub/open-data terms | Local date filter after official download; hashes and rows receipted. |
| City of Mississauga Licensed Eateries | 2,225 public licence rows | Source last modified 2019-08-27 | Mississauga eateries | Exact normalized-address match; data may no longer describe the occupant and receives no fresh-licence score | City terms; official ArcGIS service | Retained as independent historical match evidence with explicit staleness. |
| Representative feedback CSV | Visits, reach, conversations, interest, discovered opportunity, follow-up, appointments, leads, incorrect flags, failure reasons, notes | After field activity | Only recorded recommendations | Self-reported, selected-sample, and rep-dependent; rehearsal rows must be labelled | Firm-controlled local operational data | Missing feedback leaves configured priors unchanged. Recent-visit and repeated-incorrect suppressions are skipped when no records exist. |
| Listings/vacancy/ownership data | No contribution in this prototype | Not applicable | Not available | Absence materially limits intent and value confidence | No paid source or credentials used | Explicitly disclosed in every recommendation and manifest. |

## Snapshot receipt

`data/snapshot_receipt.json` records 8,342 rows, 2,911 complete street addresses, zero duplicate OSM identifiers, zero null names, Southern Ontario bounds, category/municipality counts, accepted mirror, fetch timestamp, and SHA-256. `data/source_log.md` preserves failed and successful attempts, including the initial ambiguous-area rejection.

`data/municipal_receipt_2026-07-19.json` records accepted municipal/road requests, modification metadata, filters, counts, and hashes. `data/municipal_2026-07-19.csv` SHA-256 is `48b32367821335861cb08ad5aadfb2f749c30f5d0260991f2f46c9509591e09a`; `data/roads_mississauga_2026-07-19.csv` SHA-256 is `34ee8749f4ce32356e3543b1e3879bbbf51aa99392355e6b36b60cfb3cc6f646`. Research is in `data/source_discovery.md`.

The offline map includes the required `© OpenStreetMap contributors` attribution. The snapshot retains direct `openstreetmap.org/<type>/<id>` references for audit and field correction.
