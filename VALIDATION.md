# Validation Evidence Statement

## Evidence boundaries

- **Actual measured performance:** none. No completed live field trial is included.
- **Backtested performance:** none. No historical exposure/outcome dataset was available.
- **SIMULATED performance:** all values produced by `validate.py` and `validation_results.csv`.
- **Assumed inputs:** response intercepts/multipliers, category need/reach/value priors, driving multiplier, speed, dwell time, and simulated pipeline-value scale.
- **Not yet establishable:** real conversion lift, causal value of any signal, calibration, rep productivity improvement, actual mandate value, and generalization to other municipalities.

## Same-snapshot comparison

The deterministic run on 2026-07-18 produced the following **SIMULATED** expectations. They are useful only for checking that strategies exhibit plausible value/travel trade-offs under one disclosed response model.

| Strategy | Expected decision-makers | Expected conversations | Expected leads | Expected pipeline value (CAD) | Estimated driving km | False-positive rate | Engine lead lift vs strategy |
|---|---:|---:|---:|---:|---:|---:|---:|
| engine | 6.951 | 4.031 | 1.106 | 123,606.498 | 8.688 | 0.889 | 0.000% |
| random | 6.673 | 3.870 | 0.779 | 85,486.825 | 62.806 | 0.922 | 41.943% |
| nearest_business | 6.885 | 3.993 | 0.685 | 70,082.614 | 1.503 | 0.931 | 61.397% |
| business_density | 6.968 | 4.041 | 1.341 | 115,898.906 | 0.821 | 0.866 | -17.555% |
| fixed_rule | 6.934 | 4.022 | 0.690 | 94,338.777 | 2.706 | 0.931 | 60.371% |

The result does **not** show universal dominance: business density has more simulated leads and travels less, while the engine has the highest simulated pipeline value. This trade-off is more informative than tuning assumptions until the engine wins every metric.

## Proposed real evaluation

Run an 8–12 week randomized shadow/pilot test at the rep-day level. Pre-register primary outcomes (qualified conversation and lead per field hour) and secondary outcomes (decision-maker reach, appointment, expected pipeline, kilometres, false-positive reason). Log every assigned exposure, whether visited or not, and stratify randomization by municipality, rep, weekday, and territory density. Compare intention-to-treat results with confidence intervals; separately report compliance-adjusted estimates without presenting them as randomized. Audit feedback completeness and rep effects before any model retraining.

The system should advance only if it improves a commercially weighted outcome without unacceptable travel, coverage, fairness, or feedback-quality deterioration.
