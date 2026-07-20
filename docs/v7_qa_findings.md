# v7 QA Findings Register

Opened 2026-07-19 before v7 behavior changes. Statuses: `OPEN`, `FIXED`, `NOT_REPRODUCED`, `BLOCKED_EXTERNAL`. Every `FIXED` row must link a test and receipt.

## Independent defect register

| ID | Reproduction finding | Root cause / decision | Status | Receipt target |
|---|---|---|---|---|
| D1 | The HTML requests `/assets/leaflet.js` and `/assets/leaflet.css`; `terminal_app.py` maps those exact URLs to `assets/map/*`, and the live browser console has zero errors. The path mismatch is **not reproduced**. However, the full page becomes browser-automation-unresponsive because `app.js` creates `L.canvas()` once per each of 5,000 markers. | Replace per-marker renderers with one shared/map canvas renderer; add HTTP asset regression and live DOM checks for `L`, rows, and rendered map panes. | OPEN | `tests/test_v7_defects.py`, `receipts/v7_d1_d4.json`, browser DOM receipt |
| D2 | `.table-wrap` and `.drawer` use shorthand `overflow:auto`; `#dossier-content` has no explicit scrolling contract. This is usable in some layouts but does not meet the requested selectors and can make nested drawer content ambiguous. | Set explicit `overflow-y:auto`, constrained flex/min-height behavior, and verify computed styles in the browser. | OPEN | static test + computed-style receipt |
| D3 | In the 34,173-row Terminal export, 3,801 rows are chain-flagged and 2,195 win Investor/Seller. Retail contributes 2,187 Investor wins; six Money Mart rows win Investor. | Add config-declared local-authority suppression for chain operating locations, preserve raw engine scores for audit, zero suppressed choice probabilities, and label the corporate-contact playbook. | OPEN | full before/after distribution JSON |
| D4 | `family_mandate_value` is not globally constant: six category values range 0.48–0.95 and contributions range 6.72–28.50. It is exactly constant within every category and based only on an assumed category prior. | Use the prompt's allowed downweight option because no lawful size/value measurement exists; cap mandate-family engine weight in config and reallocate to intent/timing/fit while preserving sum-to-one validation. Keep `ASSUMED` labels. | OPEN | weight/contribution share before/after JSON |
| D5 | Backend contracts exist for check-in, pins, calls, callbacks, BANT, and CSRF, but the checkpoint UI exposes only map/table/dossier. Manager/Admin/Sheets/follow-up surfaces are incomplete. | Complete as tested user journeys; do not add inactive navigation or dead buttons. | OPEN | UI E2E + day-in-life receipt |

## Ten-layer sweep

| Layer | Initial findings | Status |
|---|---|---|
| Data | Canonical rows have source URLs, but the Terminal export omits fetched/source timestamps; eight cities remain zero; per-city address-quality output absent. | OPEN |
| Math | Six configured families are auditable; D3 eligibility and D4 within-category constancy are material. METHODOLOGY parity needs line-by-line proof. | OPEN |
| Config | Engine config validates major weights, but Terminal config validation is partial; source/field/funnel knobs are not all documented; unknown keys can pass. | OPEN |
| API | GET/POST endpoints work but `API.md`, formal response schemas, uniform structured error codes, auth, and mutation coverage are incomplete. | OPEN |
| UI | D1 renderer fan-out hangs deep inspection; action workflows, tabs, history expansion, zero-console E2E, and explicit scrolling remain open. | OPEN |
| Resilience | Optional source degradation exists; a shared retry/backoff/circuit-breaker contract and degradation matrix are not complete across every network adapter/integration. | OPEN |
| Observability | Manifests and health scripts exist; structured request/run logs and ADMIN run-health surface are absent. | OPEN |
| Security | Loopback and CSP/CSRF are present; authentication, CSRF mutation regression coverage, sensitive-note warning, secret scan, and session controls remain open. | OPEN |
| Performance | Measured table 30–44 ms and dossier ~1 ms; 5,000-point payload 286–352 ms; startup roughly 28 s; `_refresh_event_state` iterates 34k and startup P(close) uses row-wise apply. | OPEN |
| Docs parity | v5 docs describe the CLI accurately but not v7 Terminal/API; every published command must be executed after final changes. | OPEN |

## Baseline measurements

```text
branch_base=eaaf9fb v6 checkpoint: terminal backend + shell
branch=v7
full_tests=29 PASS
engine_tests=9 PASS in 148.138s
demo=PASS; output verification, config change, guarded feedback, validation all exited 0

D3 chain_total=3801
D3 chain_investor_or_seller=2195
D3 Money Mart Investor rows=6

D4 rows=34173
D4 family_mandate_value unique overall=6 range=0.48..0.95
D4 family_mandate_value unique within each category=1
D4 contribution_mandate_value unique=9 range=6.72..28.50
```
