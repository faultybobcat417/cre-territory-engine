# Feature and Variable Register

## v5 governed features

| Feature | Status | Source/time discipline | Use | Leakage control |
|---|---|---|---|---|
| `lease_expiry_score` | Live when captured; currently empty | Field-observed pre-run expiry | Timing/intent | Non-quarantined `FIELD_OBSERVED` only |
| `transit_access_score` | Live | Nearest dated MiWay/TTC/HSR GTFS stop | Reachability | Snapshot at/before run |
| `vacancy_context_score` | Neutral/missing | Municipality context; no accepted current series | Timing/intent | Missing never labeled measured |
| `corporate_playbook_fit` | Live proxy | OSM brand or repeated name | Fit/reach/playbook | No ownership/DM assertion |
| `risk_adjusted_score` | Live derived | Expected value + contemporaneous confidence | Secondary rank | No future outcomes |
| Funnel outcomes | Labels only | Rep feedback after visit | Training/reporting | Never same-visit features |

Rows split by `recorded_at`; newest configured fraction is held out. Inputs must be reconstructable at prediction time. Future permits, follow-up notes, manager decisions, and the target are prohibited.

| Variable | Meaning and predictive rationale | Calculation / normalization | Stability and missing handling | Redundancy, bias, leakage risk |
|---|---|---|---|---|
| category | Clean CRE-facing taxonomy; category affects likely space need and mandate value | Deterministic precedence over OSM industrial/building/amenity/shop/office/craft tags | Relatively stable; unclassified commercial rows become `other_commercial` | OSM tagging varies by area; category is not intent and may encode mapping-community bias |
| category×engine need prior | Starting hypothesis for P(real-estate need) | Configured 0–1 prior, feedback-shrunk only after minimum sample | Quarterly review; base retained without eligible feedback | Assumed, not measured; can dominate sparse categories; never presented as causal |
| reach prior | Hypothesis that an appropriate decision-maker may be reachable at that category | Configured prior adjusted by density, access, saturation; clipped | Relatively stable; category default always present | No opening-hours or contact-role data; rep skill confounds observed reach |
| mandate-value index | Relative expected commercial value by category | Configured 0–1 index | Stable and always present | Not a dollar appraisal; favours categories believed to support larger mandates |
| local_business_count | Nearby named commercial locations; dense corridors support efficient prospecting | BallTree count within 1.5 km, excluding self | Recomputed per snapshot; zero allowed | Correlated with anchors and urban intensity; rural businesses may be under-ranked |
| local_density_score | Saturated version of local count | `log1p(count) / log1p(95th percentile)`, clipped 0–1 | Dynamic with snapshot | Same spatial coverage bias as OSM; not population density |
| same_category_count | Nearby potential competitors/peers | Category-specific BallTree count within 1.5 km | Dynamic; zero allowed | Category classification error flows into count |
| competitive_saturation_proxy | Share of nearby businesses in the same category | same-category count / max(local count, 1), clipped | Dynamic; zero-neighbour result handled | Competition is inferred; similar businesses may instead be complementary |
| low_competitive_saturation | Opportunity signal for less-crowded local category | `1 − saturation` | Dynamic | Algebraically redundant with saturation; only one enters each engine profile |
| property_mix_imbalance | Category-island proxy that may indicate relocation or under-supply | `(1 − saturation) × min(local count/8, 1)` | Dynamic; zero in very sparse areas | Shares inputs with saturation and density; deliberately limited weight |
| road_distance_km | Distance to mapped named major-road way centre | Nearest BallTree haversine distance | Recomputed with roads snapshot; unavailable signal becomes zero/degraded | Way centre is a coarse proxy and not a routing or access measurement |
| corridor_access_score | Approximate accessibility/corridor proximity | `exp(−road distance / configured decay km)` | Dynamic; zero on source failure | Correlated with density; may favour car-oriented corridors |
| anchor_distance_km | Distance to OSM mall, supermarket, department store, wholesale store, or hospital | Nearest haversine distance | Dynamic; unavailable signal becomes zero/degraded | Anchor definition is taxonomy-based; size is not measured |
| anchor_proximity_score | Nearby anchor activity proxy | `exp(−anchor distance / configured decay km)` | Dynamic | Correlated with retail density; proximity does not prove spillover |
| element_edit_age_days | Age of latest OSM element edit | Run date less OSM source timestamp | Dynamic; invalid timestamp lowers coverage and yields zero recency | Strong measurement risk: map edits are not business changes |
| recent_edit_proxy | Weak recent-change proxy | Exponential half-life decay from element edit age | Dynamic; missing becomes zero | Labelled unreliable in every row; should be replaced by event data |
| snapshot_age_days | Age of collected source record | Run date less `fetched_at` | Dynamic; invalid timestamp stops run | A fresh fetch does not guarantee every OSM tag is current |
| freshness_score | Influence retained by source evidence | Exponential half-life decay | Dynamic | Freshness and reliability are distinct; no accuracy claim |
| source_reliability | Conservative reliability factor for OSM identity/location | Source constant from snapshot | Stable; missing defaults to 0.5 | Judgment-based and globally applied despite local variation |
| signal_coverage | Share of expected signal classes present | Base identity/address/density/category plus road, anchor, timestamp; denominator also reserves absent listing/vacancy and direct ownership/lease evidence | Dynamic; missing classes reduce confidence | Availability may correlate with well-mapped affluent areas; direct intent evidence cannot be treated as covered |
| start_distance_km | Field travel-cost proxy from rep origin | Haversine distance | Daily/config-driven | Straight-line distance understates network constraints |
| feedback-adjusted prior | Guarded learning by category×engine | Beta posterior toward base, minimum n, per-pair clamp | Dynamic after field feedback | Selected exposure, rep inconsistency, and outcome gaming remain; audit log required |
| P(need), P(reach), urgency | Explainable objective components | Configured weighted equations, clipped where probabilistic | Daily | Components are model outputs, not verified facts |
| confidence_score/band | Evidence quality/consistency, not conversion probability | Weighted agreement, freshness, reliability, coverage | Daily | Can be high when all available proxies agree but the core intent assumption is wrong |
| priority_score | Relative commercial visit value | Configured positive family contributions less configured cost contribution | Daily | Sensitive to priors and family weights; should be calibrated on real outcomes |

## v3 municipal and score-family additions

| Feature | Meaning | Construction | Main limitation |
|---|---|---|---|
| municipal_match | Independent municipal evidence near a candidate | Exact normalized address for eatery licences or same-municipality permit within 0.10 km | Does not prove the named business owns, occupies, or filed the municipal row |
| permit_count_recent / baseline | Local event-window counts | Dated permits around candidate, split by configured windows | Multiple candidates can share a nearby permit; spatial dependence is expected |
| permit_rate_ratio | Recent-to-baseline local rate | Exposure-normalized windows with zero-safe denominator | Unstable at low counts; minimum-count flag guard applies |
| market_change_score/flag | Capped change signal | Permit spikes plus prior/current deltas when a prior snapshot exists | Current production has no previous OSM snapshot; flags are permit spikes only |
| family_fit | Engine/profile compatibility | Configured signal mix | Priors are expert hypotheses, not learned truth |
| family_intent | Relative need/change evidence | Prior, permit intent, market change, OSM edit proxy | Mostly inferred; edit recency is unreliable |
| family_reachability | Expected field access | Reach prior, density, roads, low saturation | Not a verified contact probability |
| family_timing | Evidence recency | Snapshot, permit, and market-change freshness | Fresh records can still be irrelevant |
| family_mandate_value | Relative commercial value | Configured category index | Not an appraisal or expected fee |
| family_cost | Normalized start distance | Straight-line distance / configured normalization | Not live traffic or network distance |
