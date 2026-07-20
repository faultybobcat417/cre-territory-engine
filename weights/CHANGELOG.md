# Weight Changelog

## 20260719-v7

- Superseded the initial 20260719 priors after the v7 audit found that the mandate-value family is an assumed category prior with no lawful candidate-level size/value measurement.
- Capped every mandate-value engine weight at 0.18 and reallocated weight to fit, intent, reachability, and timing without changing any engine's configured net family-weight total.
- Added config-governed chain-operator suppression for local Seller/Investor recommendations while retaining raw scores for audit.
- Status: incumbent priors; no field-calibration claim.
- Promotion gate remains the configured 200 field-observed-outcome calibration threshold.

## 20260719

- Added lease-expiry, transit-access, vacancy-context, and chain/corporate-playbook terms.
- Status: incumbent priors; no field-calibration claim.
- Promotion gate: a challenger must beat the incumbent on time-split, field-observed `lead_created` Brier score and decision-curve utility after the configured 200-outcome calibration threshold. Until then, incumbent weights remain live.
