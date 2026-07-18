# Methodology

## Target and unit of analysis

The unit is a **business-location-day**. The system prioritizes a field visit, not a person and not a property transaction. The configured commercial objective is:

`priority = scale × P(real-estate need) × P(reach decision-maker) × mandate-value index × urgency multiplier − travel penalty`

Every coefficient and threshold used by that objective is in `config.yaml`. The score is a relative decision value, not a calibrated probability of closing a mandate.

## Why an explainable score

There is no historical, consistently labeled Southern Ontario field-outcome dataset in this prototype. A supervised classifier would therefore turn assumed labels into a misleading appearance of accuracy. The selected method uses transparent priors and independently auditable proxy signals, preserves each objective term, and can be recalibrated once genuine outcomes accumulate. Phase 2 should compare regularized logistic or survival models with this score after outcome definitions, exposure logging, and sample size are adequate.

Alternatives rejected for the prototype:

- A language-model ranker: irreproducible and unsupported by outcome evidence.
- A pure nearest-business rule: operationally efficient but commercially blind.
- A single fixed-rule list: cannot express opportunity-engine differences or freshness.
- A large geospatial/database stack: unnecessary for 8,342 rows and inappropriate for the target laptop.

## Signals and interactions

Five engines are scored: Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant. The latter two are reported within the required leasing opportunity family but retain different signal profiles. The winner is chosen among the opportunity families enabled in configuration, so a buyer-only run uses the buyer engine instead of discarding candidates whose unrestricted winner would be leasing. Category×engine priors encode domain hypotheses; density, road proximity, property-mix imbalance, anchor proximity, low same-category saturation, and OSM edit recency alter the need term.

P(reach) combines the category reach prior with density, road access, and competitive saturation. Expected mandate value is a relative category index. Urgency uses the edit-recency and mix-imbalance proxies. Travel distance is deducted explicitly. This multiplicative form prevents a high-value mandate from dominating when need or reach is weak.

Density and anchor proximity are correlated in retail corridors. They are capped to 0–1, assigned separate limited weights, disclosed together, and monitored for redundancy. Property-mix imbalance depends partly on local category saturation, so both are not treated as independent causal effects. None of these associations proves a future CRE requirement.

## Freshness and adaptation

- The source snapshot carries a UTC `fetched_at` per row. Its influence decays exponentially: `exp(-ln(2) × age / half-life)`.
- OSM element timestamps use a shorter configurable half-life but are labelled unreliable because an edit may be cartographic maintenance rather than a business change.
- Stable category and value priors should be reviewed quarterly or when genuine outcome evidence supports recalibration.
- Daily configuration, exclusions, recent visits, and feedback are read every run.
- A sudden market event has no automatic live feed in this prototype. The operator can adjust opportunity types, territory, exclusions, and confidence; a production stage should add licensed listing, vacancy, permit, and macro-series change detection with capped daily movements and human review.

Meaningful learning requires the configured minimum number of visited outcomes for a category×engine pair. Production learning accepts only evidence statuses explicitly allowed in configuration (`FIELD_OBSERVED` by default), and exact duplicate representative/location/timestamp submissions are rejected. The success indicator uses lead, appointment, follow-up, or medium/high interest, excludes records marked incorrect, and applies Beta-style shrinkage toward the base prior. Each adjustment is clamped and written to `data/update_log.jsonl`. The guard reduces the influence of small samples and inconsistent rep entry; it does not remove selection bias or differences between representatives.

## Confidence

Confidence is a 0–1 weighted combination of:

- opportunity-engine margin and within-engine signal agreement;
- source snapshot freshness;
- configured OSM source reliability;
- availability of density, road, anchor, and timestamp evidence.

Bands are configured. A High band means the available signals are relatively consistent and fresh, not that the inferred need is verified.

## Geographic selection and route

Eligible candidates are clustered with deterministic k-means using the configured seed. Each cluster must contain at least 10 candidates. Cluster utility is the sum of its top 10 scores less a start-to-centroid penalty. The selected 10 are ordered by nearest neighbour from the rep start and improved with deterministic 2-opt. Straight-line legs are converted to an estimated driving distance using a configurable multiplier; duration adds configured driving speed and dwell time. This is operational planning, not live traffic routing.

## Validation

`validate.py` compares the engine with deterministic random, nearest-business, business-density, and fixed-rule baselines on the same eligible snapshot. The response probabilities are **SIMULATED** from parameters in `config.yaml`. Metrics include expected decision-makers reached, conversations, leads, pipeline value, distance, false-positive rate, and engine lift versus each strategy. `VALIDATION.md` defines which evidence can and cannot be claimed.

## When not to trust the system

Do not rely on it when the snapshot exceeds the chosen age limit, municipal coverage is missing, fewer than 10 legitimate candidates survive, addresses no longer resolve, the rep start is outside the configured territory, or the decision requires confirmed ownership, vacancy, lease expiry, financial capacity, or motivation. It should never replace field verification, legal diligence, or a licensed broker's judgment.
