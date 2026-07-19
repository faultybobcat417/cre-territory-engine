# Methodology

## v5 conversion and risk terms

The frozen hierarchy is in `OUTCOME_TAXONOMY.md`; `lead_created` is the first supervised target. Lease-expiry proximity is a category-specific timing curve centered 9-18 months before expiry, with faster decay after expiry. It activates only for field-observed, non-quarantined dates. Transit access decays exponentially from the nearest accepted official GTFS stop. Chain detection uses an explicit OSM brand or at least three repeated normalized names; it changes playbook and small fit/reach terms but never asserts ownership.

Vacancy is mandatory context, but no lawful municipality-level commercial series was established. `UNAVAILABLE_NEUTRAL` is 0.50 and explicitly not a vacancy rate. It prevents missing evidence from masquerading as either tight or loose conditions.

Secondary risk-adjusted score = `expected-value score / max(1 - confidence, uncertainty_floor)`. Expected value remains primary by default; config can switch ranking without changing displayed values. This is a Sharpe-style priority heuristic, not a calibrated return.

Stages are `PRIORS_ONLY` (<200 real visited outcomes), `CALIBRATED_PRIORS_ELIGIBLE` (>=200), and `SUPERVISED_ELIGIBLE` (>=500). Logistic regression is first. Gradient boosting is considered only after a time-split challenger improves Brier score, reliability, and decision utility without leakage. The newest 25% is untouched test data; transforms/calibration fit earlier rows only.

Weights live in `weights/YYYYMMDD.yaml`. A challenger replaces the incumbent only with a versioned promotion receipt. Current governance retains the identical incumbent and executes no promotion.

## Target and unit of analysis

The unit is a **business-location-day**. The system prioritizes a field visit, not a person and not a property transaction. The configured commercial objective is:

`priority_e = 100 × (Σ positive_family_weight[e,f] × family_value[f] − cost_weight[e] × cost_value)`

Each family value is a configured weighted sum of named signals. The six families are fit, intent, reachability, timing, mandate value, and cost. Positive family weights sum to 1.0 for every engine; cost is separately subtracted. Every coefficient used by `score_candidates` is declared in `config.yaml`. `p_need`, `p_reach`, and `urgency_multiplier` are explanatory projections of the winning families; priority is a relative visit-ranking value, not a calibrated probability or closing forecast.

## Why an explainable score

There is no historical, consistently labeled Southern Ontario field-outcome dataset in this prototype. A supervised classifier would therefore turn assumed labels into a misleading appearance of accuracy. The selected method uses transparent priors and independently auditable proxy signals, preserves each objective term, and can be recalibrated once genuine outcomes accumulate. Phase 2 should compare regularized logistic or survival models with this score after outcome definitions, exposure logging, and sample size are adequate.

Alternatives rejected for the prototype:

- A language-model ranker: irreproducible and unsupported by outcome evidence.
- A pure nearest-business rule: operationally efficient but commercially blind.
- A single fixed-rule list: cannot express opportunity-engine differences or freshness.
- A large geospatial/database stack: unnecessary for 8,342 rows and inappropriate for the target laptop.

## Signals and interactions

Five engines are scored: Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant. The latter two are reported within the required leasing opportunity family but retain different signal profiles. The winner is chosen among the opportunity families enabled in configuration, so a buyer-only run uses the buyer engine instead of discarding candidates whose unrestricted winner would be leasing. Category×engine priors encode domain hypotheses; density, road proximity, property-mix imbalance, anchor proximity, low same-category saturation, and OSM edit recency alter the need term.

Reachability combines category reach, density, road access, and low competitive saturation. Timing combines snapshot, permit, and market-change freshness. Mandate value is a relative category index. Cost is normalized straight-line distance from the representative start. Configured family caps and weights make every contribution visible in `audit_candidates.csv`.

Density and anchor proximity are correlated in retail corridors. They are capped to 0–1, assigned separate limited weights, disclosed together, and monitored for redundancy. Property-mix imbalance depends partly on local category saturation, so both are not treated as independent causal effects. None of these associations proves a future CRE requirement.

## Independent municipal evidence and change detection

OSM candidates are independently joined to municipal records using two declared rules: exact normalized address for City of Mississauga licensed eateries, and same-municipality building-permit proximity within 0.10 km. The current join matches 5,703/8,342 candidates (68.3649%): 623 licence-address matches and 5,430 permit-proximity matches. Matching is evidence of a municipal row near the public location, not proof that the named business filed the permit or currently holds the licence.

Permit intent uses recent versus baseline event windows, source freshness, and a capped permit-rate ratio. `market_change.py` detects new/removed/category-shifted OSM locations when a previous snapshot is configured, removal clusters, and permit-grid spikes. The current production manifest states that no prior snapshot is available; it therefore reports permit spikes only. Synthetic acceptance tests prove all change modes without mutating production inputs.

## Freshness and adaptation

- The source snapshot carries a UTC `fetched_at` per row. Its influence decays exponentially: `exp(-ln(2) × age / half-life)`.
- OSM element timestamps use a shorter configurable half-life but are labelled unreliable because an edit may be cartographic maintenance rather than a business change.
- Stable category and value priors should be reviewed quarterly or when genuine outcome evidence supports recalibration.
- Daily configuration, exclusions, recent visits, and feedback are read every run.
- Dated municipal permit feeds provide a bounded change signal. Listings, vacancy, ownership, lease, macroeconomic, and live-traffic feeds remain unavailable.

Meaningful learning requires the configured minimum number of visited outcomes for a category×engine pair. Production learning accepts only evidence statuses explicitly allowed in configuration (`FIELD_OBSERVED` by default), and exact duplicate representative/location/timestamp submissions are rejected. The success indicator uses lead, appointment, follow-up, or medium/high interest, excludes records marked incorrect, and applies Beta-style shrinkage toward the base prior. Each adjustment is clamped and written to `data/update_log.jsonl`. The guard reduces the influence of small samples and inconsistent rep entry; it does not remove selection bias or differences between representatives.

## Confidence

Confidence is a 0–1 weighted combination of:

- opportunity-engine margin and within-engine signal agreement;
- source snapshot freshness;
- configured OSM source reliability;
- availability of density, road, anchor, and timestamp evidence.

Bands are configured. A High band means the available signals are relatively consistent and fresh, not that the inferred need is verified.

## Geographic selection and route

Eligible candidates are clustered with deterministic k-means using the configured seed. Each cluster must yield 10 candidates after configured concentration guards (`max_per_address`, `max_per_category`, and `max_per_engine`). Cluster utility is the guarded top-10 score sum less a start-to-centroid penalty. The selected 10 are ordered by nearest neighbour and improved with deterministic 2-opt. Straight-line legs become estimated driving distance through a multiplier; schedule ETAs add configured speed, dwell, and a fixed lunch interval. This is planning, not live traffic routing.

The five-day plan takes the top 50 eligible scored rows and creates 10 routed stops per business day. A non-quarantined `not_home`/`missed_visit` record with no due date or a due date within the planning window is prioritized and marked `resurfaced`. Daily concentration caps are enforced when the eligible pool supports them. If a deliberately constrained what-if configuration cannot fill 50 under those caps, only week-plan caps relax and the manifest records `week_plan_constraints_relaxed=true`; the primary daily 10 never relax. Two representative territories split the top 50 deterministically by longitude into equal 25-row assignments; their GeoJSON bounding polygons are planning aids, not legal or exclusive sales boundaries.

## Validation

`validate.py` compares the engine with deterministic random, nearest-business, business-density, and fixed-rule baselines on the same eligible snapshot. The response probabilities are **SIMULATED** from parameters in `config.yaml`. Metrics include expected decision-makers reached, conversations, leads, pipeline value, distance, false-positive rate, and engine lift versus each strategy. `VALIDATION.md` defines which evidence can and cannot be claimed.

## When not to trust the system

Do not rely on it when the snapshot exceeds the chosen age limit, municipal coverage is missing, fewer than 10 legitimate candidates survive, addresses no longer resolve, the rep start is outside the configured territory, or the decision requires confirmed ownership, vacancy, lease expiry, financial capacity, or motivation. It should never replace field verification, legal diligence, or a licensed broker's judgment.
