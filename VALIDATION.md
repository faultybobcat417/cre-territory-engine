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
| engine | 5.134 | 2.978 | 0.794 | 123,118.857 | 9.299 | 0.921 | 0.000% |
| random | 5.175 | 3.001 | 0.797 | 85,551.680 | 62.806 | 0.920 | -0.337% |
| nearest_business | 5.268 | 3.055 | 0.789 | 80,285.500 | 1.503 | 0.921 | 0.695% |
| business_density | 4.795 | 2.781 | 0.785 | 106,536.037 | 2.281 | 0.922 | 1.217% |
| fixed_rule | 5.439 | 3.155 | 0.894 | 116,667.369 | 22.929 | 0.911 | -11.171% |

The result does **not** show universal dominance: the fixed rule has more simulated leads, nearest business travels less, and the engine has the highest simulated pipeline value with much less travel than random or fixed-rule selection. This honest trade-off is more informative than tuning assumptions until the engine wins every metric.

## Proposed real evaluation

Run an 8–12 week randomized shadow/pilot test at the rep-day level. Pre-register primary outcomes (qualified conversation and lead per field hour) and secondary outcomes (decision-maker reach, appointment, expected pipeline, kilometres, false-positive reason). Log every assigned exposure, whether visited or not, and stratify randomization by municipality, rep, weekday, and territory density. Compare intention-to-treat results with confidence intervals; separately report compliance-adjusted estimates without presenting them as randomized. Audit feedback completeness and rep effects before any model retraining.

The system should advance only if it improves a commercially weighted outcome without unacceptable travel, coverage, fairness, or feedback-quality deterioration.
