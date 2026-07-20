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
| 2026-07-19 | Repair the LEADS table at its source by changing its declared range from 21 to 20 columns | Post-process the XLSX or suppress Excel repair warnings | `leads_export.csv` has exactly 20 headers; the old `A1:U11` table range generated a synthetic `Column21`. The corrected `A1:T11` range now matches the sheet and strict OOXML validation. |
| 2026-07-19 | Keep all v5 implementation on the `v5` branch after a no-fast-forward v3 integration commit on `main` | Develop directly on `main` or squash v3 | Preserves the required integration boundary and leaves the new work isolated. |
| 2026-07-19 | Freeze `lead_created` as the first supervised target | Appointment, mandate, or interest composite | Lead is revenue-adjacent and attainable; mandate is delayed/sparse and appointment can reward unqualified activity. |
| 2026-07-19 | Keep vacancy at `UNAVAILABLE_NEUTRAL` until a licensed municipal commercial series is accepted | Insert market-report figures as municipal facts or omit silently | A neutral missing-evidence state preserves the term without fabricated precision. |
| 2026-07-19 | Exclude explicit individual-name patterns and all person-source fields from outputs | Retain public sole-proprietor names | PIPEDA/business-entity scope is stricter than publication; privacy outranks coverage. |
| 2026-07-19 | Retain priors and block promotion at zero real outcomes | Train/calibrate on simulated demo rows | Simulated rows cannot establish predictive accuracy. |

## v6 prompt meta-critique (recorded before implementation)

The v6 brief is directionally strong but contains requirements that cannot all be interpreted literally at once. The implementation uses the following defensible readings and will keep unresolved external dependencies in `DISCLOSURES.md` rather than simulating success.

1. **Offline satellite imagery conflicts with the lawfulness rule.** A free local app cannot lawfully redistribute cached Esri/Google-style satellite tiles merely because they are technically downloadable; provider terms and attribution obligations control. The offline acceptance target therefore means the full demo workflow and an honest local vector basemap work without Wi-Fi. Satellite is enabled only when an explicitly licensed local tile set is supplied or through the already disclosed online attributed layer. It will never be relabelled or faked.
2. **“After every change” is not an executable unit of work.** A file save, formatting pass, generated artifact, and logical behavior change are different events. The full 121-second engine suite plus multi-minute demo will run at each coherent TDD checkpoint and before every commit, while focused failing tests run first and after each implementation edit. This preserves the requested safety property without pretending that every byte write received a separate clean-room run.
3. **“All acceptance lines pass” conflicts with unavailable third-party credentials.** Real connectors can be implemented and exercised against deterministic credentialed mock endpoints, while the actual Google/CRM/SMTP production credential path remains unverified until secrets are supplied. Queue-and-flush behavior can be fully receipted offline. No mocked endpoint will be described as a production live sync.
4. **“Zero placeholders” conflicts with the required neutral vacancy placeholder.** “Zero placeholders” is read as no TODOs, fake implementations, invented records, or unlabeled UI stubs. `UNAVAILABLE_NEUTRAL` is a governed missing-evidence state explicitly required by the same prompt and is not a measurement.
5. **The performance targets need test boundaries.** “Interactions <2 s” is measured as server response time over the complete local 34k universe on this machine. “Sub-200 ms cached UI” is measured for cached API responses and local action-state changes, excluding browser startup, first data load, external sync, and an engine run.
6. **P(close) v1 has no empirical probability semantics.** Until the >=200 real-outcome gate opens, the value is a config-governed ranking heuristic mapped to 0–1 and labelled `HEURISTIC` anywhere it appears. Expected value is consequently heuristic P(close) times an assumed mandate value, not forecast revenue.
7. **“Current” feeds and “blind spot resolved” are underspecified.** Every source will carry retrieval/effective dates and a configured freshness threshold. A municipality counts as resolved only with accepted nonzero lawful records; a documented adapter that returns zero or a failed discovery attempt remains a disclosed gap.
8. **The 34k map and 200 ms interaction goals pull in opposite directions.** The Terminal will keep all candidates queryable while using local viewport/bounded-point responses and canvas/grid aggregation rather than creating 34k heavyweight DOM markers. The row count and filters remain server-authoritative.
9. **“No hard-coded weights or lists” cannot literally include schemas and taxonomies.** Model weights, mandate values, thresholds, contact windows, municipality coverage targets, and source registries belong in versioned configuration. Protocol constants, accepted event names, required privacy fields, and column schemas remain validated code contracts.
10. **The prompt cites empirical percentages without sources.** They are design context only and will not be repeated as measured project results. The engine’s own claims remain tied to local receipts, field outcomes, or clearly labelled assumptions.
11. **Step 0 assumed a configured Git upstream and a clean generated-output tree.** `git pull --ff-only` was attempted but `v5` has no upstream. Regenerated 2026-07-18 demo artifacts were isolated in recoverable stashes before branching; no user data or committed baseline was discarded.

## v7 prompt meta-critique (recorded before v7 defect work)

1. **Step 0 and “meta-critique first” conflict.** The prompt explicitly required committing the already-uncommitted v6 tree before anything else. The recoverability instruction took precedence: commit `eaaf9fb` secured that state, branch `v7` was created, and this critique is the first v7 content change.
2. **“Every business on Earth” is neither this product's lawful scope nor measurable acceptance.** The defensible target is every privacy-eligible business in the configured, accepted Southern Ontario snapshots. UI totals, zero-count cities, source age, and coverage gaps must remain visible; the app must not imply global completeness.
3. **“Pulled live” cannot mean querying every upstream during interactive use.** It conflicts with offline operation, deterministic scoring, public-source capacity, and immutable-receipt discipline. Live-where-lawful means a real refresh adapter with retries, backoff, breaker state, dated snapshots, and a visible last-success age. Interactive requests use the last accepted snapshot.
4. **The independent defect register contains hypotheses, not facts.** D1 says the server exposes a different path than the HTML requests, but checkpoint code explicitly maps `/assets/leaflet.js` and `/assets/leaflet.css` to the vendored files. D4 says mandate value is constant across all 34,173 rows, while the governing configuration has category-specific priors. Each defect must be reproduced quantitatively; a not-reproduced defect still requires a regression test and receipt.
5. **Chain status does not prove tenancy or property authority.** A chain-branded operating location strongly supports a corporate-contact playbook but does not prove whether the chain owns or leases the real estate. Suppression will be config-governed and limited to operator-level Seller/Investor recommendations where the evidence cannot support local disposition authority; the UI will say why.
6. **Per-candidate mandate value lacks direct size/property evidence.** Business density, chain status, and category are proxies, not square footage or fee estimates. D4 permits differentiation or downweighting. The choice must follow the variance/concentration audit and remain labelled `ASSUMED`; no proxy will be described as measured value.
7. **A “gate code” can be more sensitive than a normal business-card field.** Free-pin notes may store lawful operational access instructions supplied by an authorized rep, but the UI will warn against passwords, alarm codes, personal phone numbers, or sensitive security credentials. Prototype local storage is not a shared secrets vault.
8. **“Live in the Sheet” and production CRM/email remain credential-dependent.** Queue, flush, idempotency, and protocol behavior can be exercised against local credentialed test endpoints. Actual third-party-account success cannot be claimed without operator credentials.
9. **Performance boundaries need precise receipts.** Startup is measured from process invocation to the first healthy response on this Mac; cached interaction is measured as local API round-trip after startup; browser paint and external sync are reported separately. The current 34k startup is known to exceed 10 seconds and is a real v7 defect.
10. **“After every change” remains a logical-checkpoint rule.** Focused red/green tests run per behavior edit; the 100+ second engine test and multi-minute demo run after every coherent checkpoint and before each commit. Documentation-only corrections are included in the next checkpoint.
11. **“Nothing left to enhance” is unbounded.** Completion means every finite v7 checklist line has a truthful receipt, every fixable QA finding is closed, and remaining external/evidence limits are disclosed. It cannot mean claiming a local prototype has no possible future improvement.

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

### v3 final hostile rubric view

Problem 9/10; Data 13/15; Rigour 17/20; Commercial 17/20; Geography 14/15; Engineering 9/10; Honesty 10/10 (89/100). At that v3 checkpoint, remaining weaknesses were no field outcomes, no direct intent/ownership/listing data, no live road-network routing, OSM coverage variation, and only two municipalities; v5 coverage work is recorded separately below.

## v5 red-team rounds

### v5 Round 1 — evidence, privacy, and state

1. A title-plus-name operating record could escape the first person-name regex. The guard now handles dotted/undotted honorifics, runs before both scoring paths, and the final privacy audit reports zero hits across production outputs.
2. Same-date history reruns compared only with an earlier date, falsely treating every record as new. History now compares an existing same-date run first; the second identical run reports 0 new and 0 closures.
3. Vacancy pressure had no accepted municipal commercial series. The term remains config-wired but is explicitly `UNAVAILABLE_NEUTRAL`; it cannot masquerade as a measured rate.

### v5 Round 2 — artifact survivability and usability

1. Applying body styles to nearly one million CANDIDATES cells exhausted Node at both 2 GB and 4 GB. The builder now keeps the full table range-backed, applies column properties once, uses bounded previews, and exports all 34,173 rows on the target 8 GB machine.
2. The first route PDF rendered a multilingual business name as boxes. It now registers an installed Unicode font; the rendered one-page PDF was visually inspected with the name intact.
3. Visual review caught `website nan` in INTEL and a stale `v3` label in LEADS. Missing websites now produce a verification instruction and every CRM row is labelled `CRE Territory Engine v5`; the verifier rejects either regression. The supported runner also removes artifact inspection sidecars after success.

### v5 Round 3 — operational survivability and rep scope

1. The daily wrapper published existing data but did not execute fetch/normalize. It now calls `refresh_sources.py`, which fetches missing dated sources or hash-verifies existing immutable snapshots before scoring.
2. Three snapshot writers could overwrite an existing same-date file. Municipal adapters, GTFS assembly, municipal assembly, and universe assembly now reuse only hash-verified snapshots and fail on missing/mismatched receipts; unchanged mtimes prove the idempotent path.
3. Balanced two-rep books existed, but explicit daily picks existed only for the configured route. `rep_daily_routes.csv` now contains exactly 10 ranked, globally collision-free picks for each prototype rep, with manifest and verifier assertions.

After Round 3, no material fixable defect remained. Remaining limitations are disclosed evidence gaps: no real outcomes, no accepted commercial vacancy series, variable OSM completeness, eight zero-count configured municipalities, no paid ownership/listing data, and no live road-network traffic routing.
