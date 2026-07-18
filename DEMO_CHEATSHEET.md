# Demo Cheatsheet

## Exact offline demo

```bash
./setup.sh
./demo.sh
```

`setup.sh` verifies local dependencies. `demo.sh` runs the daily engine, artifact checks, a temporary radius-change demonstration, a temporary guarded-feedback demonstration, and the four-baseline validation. After initial setup, the demo needs no network.

## How it works in 10 bullets

1. Reads 8,342 real OSM commercial locations from the committed snapshot.
2. Restricts municipalities, asset classes, complete street addresses, radius, exclusions, recent visits, and confidence.
3. Computes local density, same-category saturation, property-mix imbalance, anchor and major-road proximity, and freshness.
4. Applies separate Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant profiles.
5. Multiplies P(need), P(reach), mandate value, and urgency, then deducts travel cost.
6. Explains the strongest contributions and labels measured, inferred, proxy, and unreliable evidence.
7. Selects one coherent high-value territory from deterministic clusters.
8. Routes 10 stops from Mississauga City Hall with nearest-neighbour plus 2-opt.
9. Writes the field CSV, Google Sheets-ready workbook, offline map, audit file, and manifest.
10. Uses minimum-sample, shrunk, clamped feedback to adapt future category×engine priors.

## Three recommendations to explain live

- **Eland:** an OSM-verified industrial/warehouse address in the chosen Timberlea corridor. Leasing — Tenant leads because the configured industrial tenant prior and mandate value are high, with dense nearby commercial activity. Ask about lease expiry, space constraints, expansion, and relocation triggers. State clearly that lease timing and need are unverified.
- **The Granite Spot Ltd.:** an office-classified location early in the route. Its score is lower than the industrial stops but it improves route coherence and has strong nearby commercial density. Explain the travel penalty and show that route position differs from pure priority rank.
- **Redmond Williams Distributing:** another real warehouse record in the tight daily cluster. Use it to show source URL traceability, major-road/anchor proxies, and the same field-verification warning.

## Visible configuration change

The demo changes `max_travel_radius_km` from 25 to 5 in a temporary YAML file. It prints businesses removed and added, proves the sets differ, and leaves `config.yaml` untouched.

## Feedback demonstration

The demo records three `SIMULATED_DEMO` successful visits through `feedback.py` into temporary logs. Entries one and two leave the prior unchanged. Entry three reaches the configured minimum sample and prints the old and new clamped prior. The production feedback log remains empty.

## Missing/stale data

- Remove or rename the snapshot: the run stops and names the missing file; it never creates synthetic candidates.
- Remove road data: scoring continues with a degraded manifest and zero road proxy.
- Set `fail_on_stale_snapshot: true` and an age limit below the snapshot age: the run stops.
- The shipped default warns that listings, vacancy, ownership, lease, and decision-maker data are unavailable.

## Likely questions

- **Is High confidence a conversion probability?** No. It means the available evidence is fresh, present, and comparatively consistent.
- **Are the businesses real?** They are real OSM snapshot records with per-row URLs; current operation still needs field verification.
- **Why not machine learning?** There are no reliable labeled field outcomes yet. The explainable baseline is the correct Phase-1 comparator.
- **Does feedback immediately chase one rep's opinion?** No. Minimum n, shrinkage, clamping, cooldowns, incorrect thresholds, and an append-only update log limit instability.
- **Why no street basemap?** The field map is guaranteed offline and does not pretend to provide live navigation.
- **Did the engine beat every baseline?** No. Under the declared simulation it leads expected pipeline value, but fixed rule leads simulated leads and nearest business travels less.

## Next production stage

Run a pre-registered rep-day pilot; add licensed listing/vacancy/permit/business-licence feeds, road-network travel time, CRM/calendar integration, identity/access controls, and complete exposure logging. Train a supervised model only after the resulting labels are large, consistent, and leakage-audited.
