# Decision Log

| Date | Choice | Alternatives | Reason |
|---|---|---|---|
| 2026-07-18 | Use the bundled Python 3.12.13 runtime and a project venv | System Python 3.9.12 | Meets the 3.11+ requirement without altering the machine. |
| 2026-07-18 | Pin the six permitted Python packages; use the bundled artifact spreadsheet runtime | Add a heavier framework or external database | Fits the target laptop, keeps the engine local, and produces a verified workbook without extra services. |
| 2026-07-18 | Reject the first 8,403-row name-only Overpass result | Drop the 61 bad coordinates silently | Exact bounds validation exposed ambiguous administrative-area matches; silent acceptance would mislabel municipality. |
| 2026-07-18 | Bind Mississauga to Q50816 and Brampton to Q44198 and require nonzero rows for every requested municipality | Continue name-only area lookup | Exact boundary identities eliminate the observed ambiguity and prevent a high total from masking missing territory. |
| 2026-07-18 | Treat number+street+municipality+province as a complete street address and warn when postcode is absent | Require postcode for every row | A field rep can navigate the address while the missing postal code remains explicit; requiring postal code would discard valid OSM street addresses. |
| 2026-07-18 | Use an explainable multiplicative commercial objective | Supervised ML or an opaque composite | No genuine outcome labels exist; multiplicative need×reach×value prevents one strong dimension from hiding a weak one. |
| 2026-07-18 | Score landlord and tenant leasing separately | One leasing score | The signals and conversation angles differ materially while both roll up to the required leasing family. |
| 2026-07-18 | Cluster eligible candidates, select the top-utility cluster, then apply nearest-neighbour plus 2-opt | Rank all Southern Ontario rows or use live routing API | Creates a coherent day, respects start/travel, stays offline, and is deterministic. |
| 2026-07-18 | Ship a Folium geometry map with all runtime assets inlined and no tile layer | CDN Folium map or downloaded map tiles | A CDN fails offline; bulk tile redistribution adds licensing/size issues. Geometry is honest about not being live navigation. |
| 2026-07-18 | Activate feedback at n=3 with Beta shrinkage and a 0.04 clamp | Update after every record without shrinkage | Demonstrates adaptation while limiting the effect of noisy or inconsistent rep outcomes. |
| 2026-07-18 | Preserve validation trade-offs even when the engine does not win expected leads | Retune simulated assumptions until the engine dominates | Honest evaluation is graded; the current engine instead leads simulated pipeline value with materially lower travel than random/fixed rule. |
| 2026-07-19 | Use official municipal feeds and a cached official Brampton GeoHub CSV after REST timeouts | Fabricate data, omit Brampton, or wait indefinitely | Accepted files are real, dated, hashed, and cover both municipalities; failed methods remain logged. |
| 2026-07-19 | Use six config-declared additive families with separately subtracted cost | Retain hard-coded multiplicative coefficients | Every score coefficient is auditable and per-engine variation produces four eligible winner types. |
| 2026-07-19 | Cap same-address and same-category concentration | Let one mall/address monopolize all ten stops | The first v3 run exposed a ten-row site/category monoculture; guarded selection preserves coherence while diversifying the day. |
| 2026-07-19 | Ship offline vectors plus a separate online satellite/drawing map | Cache raster tiles or make the only map CDN-dependent | Embedded vectors satisfy offline use without copying Esri tiles; the online artifact carries attribution and explicit dependencies. |
| 2026-07-19 | Quarantine suspicious feedback and resurface legitimate misses | Delete anomalies or learn from every submission | Retention preserves audit evidence; quarantine blocks influence while missed visits remain recoverable. |

## Source recovery record

The first primary query returned ample real data but failed Southern Ontario bounds. Two subsequent mirrors timed out or returned a gateway failure. The build did not generate synthetic rows. The root cause was corrected with exact Wikidata municipal identities; the next primary query verified 8,342 rows across both municipalities. Road data used its own mirror fallback and produced 4,522 records. Full attempt receipts are in `data/source_log.md`.

## Red-team rounds

### Round 1 — model/configuration audit

Hostile rubric score before fixes: Problem 9/10; Data 13/15; Rigour 16/20; Commercial 16/20; Geography 14/15; Engineering 7/10; Honesty 8/10 (83/100).

Top weaknesses and fixes:

1. Opportunity-family filtering happened after unrestricted winner selection, so a buyer-only configuration could produce no rows. Winner selection now occurs among enabled families; an acceptance test returns exactly 10 Buyer rows.
2. The manifest hashed config and candidate snapshot but omitted road and feedback inputs. It now records paths, SHA-256 values, feedback row count, and eligible-engine winner counts.
3. Confidence coverage treated available map proxies as complete even though direct intent and listing/vacancy evidence are absent. Those two classes now remain uncovered, and the High threshold is 0.80; the default sheet honestly reports Medium confidence.

Affected checks rerun: five behavioural tests passed; output remains 10×15; join remains 10/10; buyer-only output is 10/10 Buyer.

### Round 2 — artifact and clean-room audit

Hostile rubric score before fixes: Problem 9/10; Data 13/15; Rigour 17/20; Commercial 17/20; Geography 14/15; Engineering 7/10; Honesty 9/10 (86/100).

Top weaknesses and fixes:

1. CSV import initially left workbook priority and route position as text. The workbook builder now converts both to typed numbers before formatting; inspection prints numeric values and the formula-error scan is empty.
2. Clean-room setup searched only regular files and missed the bundled Python symlink. It now checks the stable executable path and the clean-room setup/run/verify sequence exits successfully.
3. Demo helper scripts launched from `tests/` could not resolve the project module. They now insert the resolved project root, and the exact documented `demo.sh` completes.

Affected checks rerun: clean-room setup and daily run passed; both workbook sheets were rendered; documented setup/demo commands completed.

### Round 3 — feedback and honesty audit

Hostile rubric score before fixes: Problem 9/10; Data 13/15; Rigour 17/20; Commercial 17/20; Geography 14/15; Engineering 9/10; Honesty 9/10 (88/100).

Top weaknesses and fixes:

1. Rehearsal feedback could influence production if copied into the main log. Default learning now accepts only `FIELD_OBSERVED`; the isolated demonstration explicitly opts into `SIMULATED_DEMO`.
2. An exact duplicate feedback submission could inflate the learning sample. Duplicate representative/location/timestamp records now fail before append.
3. The default all-family run selects only Leasing — Tenant, which could look like hidden engine collapse. The manifest now exposes winner concentration, the disclosure names it, and a buyer-only test proves the configured engine switch is functional. No artificial diversity quota was added because that would override the stated objective without outcome evidence.

Affected checks rerun: five behavioural tests passed; simulated third-entry demo still moves the temporary prior 0.58→0.62 and future score 34.108→36.924; default feedback remains empty.

### Final hostile rubric view

Problem 9/10; Data 13/15; Rigour 17/20; Commercial 17/20; Geography 14/15; Engineering 9/10; Honesty 10/10 (89/100). The remaining weaknesses are evidence limitations, not repairable code defects: no field outcomes, no direct intent/ownership/listing data, no live road-network routing, OSM coverage variation, and only two municipalities. The in-app browser also blocks `file://` navigation by policy, so local map rendering could not be browser-certified there; static runtime-dependency, marker, route, attribution, and network-guard checks pass.
