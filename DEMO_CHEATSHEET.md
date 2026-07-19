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
3. Independently joins official municipal permits/licences and computes density, saturation, mix, anchor/road proximity, and freshness.
4. Applies six configured families to Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant.
5. Adds auditable fit/intent/reachability/timing/value contributions and subtracts cost.
6. Explains the strongest contributions and labels measured, inferred, proxy, and unreliable evidence.
7. Selects one coherent high-value territory from deterministic clusters.
8. Routes 10 stops from Mississauga City Hall with nearest-neighbour plus 2-opt.
9. Writes workbook, offline+online maps, ETA/ICS/week plan, balanced territories, CRM, timeline, audit, and manifest artifacts.
10. Quarantines anomalies and uses only minimum-sample, shrunk, clamped legitimate feedback to adapt priors.

## Three recommendations to explain live

- **Deeth & Co. LLP Chartered Accountants:** an office location where Leasing — Landlord wins; show its municipal match, family contributions, and route-first position.
- **Credit River Dental Centre:** a medical Buyer result proving the selected list is not a leasing monoculture; a nearby permit is not attributed to the business itself.
- **Archtop Coffee and Bar:** a Leasing — Tenant result; show category/address caps and explain that licence/permit proximity remains proxy evidence.

## Visible configuration change

The demo changes `max_travel_radius_km` from 25 to 0.45 in a temporary YAML file. It prints businesses removed and added, proves the sets differ, and leaves `config.yaml` untouched.

## Feedback demonstration

The demo records three `SIMULATED_DEMO` successful visits through `feedback.py` into temporary logs. Entries one and two leave the prior unchanged. Entry three reaches the configured minimum sample and prints the old and new clamped prior. The production feedback log remains empty.

## Missing/stale data

- Remove or rename the snapshot: the run stops and names the missing file; it never creates synthetic candidates.
- Remove all configured road data: scoring continues with a degraded manifest and zero road proxy.
- Set `fail_on_stale_snapshot: true` and an age limit below the snapshot age: the run stops.
- The shipped default warns that listings, vacancy, ownership, lease, and decision-maker data are unavailable.

## Likely questions

- **Is High confidence a conversion probability?** No. It means the available evidence is fresh, present, and comparatively consistent.
- **Are the businesses real?** They are real OSM snapshot records with per-row URLs; current operation still needs field verification.
- **Why not machine learning?** There are no reliable labeled field outcomes yet. The explainable baseline is the correct Phase-1 comparator.
- **Does feedback immediately chase one rep's opinion?** No. Minimum n, shrinkage, clamping, cooldowns, incorrect thresholds, and an append-only update log limit instability.
- **Why two maps?** The vector map is guaranteed offline; the satellite/drawing map is explicitly online and attributed.
- **Did the engine beat every baseline?** No. Under the declared simulation it leads expected pipeline value, but fixed rule leads simulated leads and nearest business travels less.

## Next production stage

Run a pre-registered rep-day pilot; add licensed listing/vacancy/permit/business-licence feeds, road-network travel time, CRM/calendar integration, identity/access controls, and complete exposure logging. Train a supervised model only after the resulting labels are large, consistent, and leakage-audited.
