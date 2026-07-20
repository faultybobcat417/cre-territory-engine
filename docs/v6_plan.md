# v6 Gate 2 — TDD-Ordered Implementation Plan

Every behavior batch starts red, is implemented to green, runs its focused tests, then runs `tests/test_engine.py` and `./demo.sh` at the checkpoint. Receipts capture command, exit code, key counts/timings, and relevant hashes.

## Checkpoint A — Terminal read path

1. Write failing tests for config validation, heuristic P(close)/EV labelling, server pagination/filter/sort, bounded map points, dossier completeness, and three-sample output.
2. Add `config_terminal.yaml` with probability mapping, mandate values, thresholds, filters, contact windows, persistence paths, auth/integration modes, and freshness gates.
3. Implement a pure service layer over the canonical v5 outputs and a standard-library localhost HTTP adapter.
4. Add local HTML/CSS/JS and vendored Leaflet references; implement split map/table, dossier, empty states, keyboard loop, manager/admin shells only when backed by real endpoints.
5. Time full-universe cold/warm API paths and write `receipts/terminal_performance.json`.

Checkpoint receipt: focused Terminal tests; existing engine suite; demo; dependency/CDN grep; launch/health smoke.

## Checkpoint B — Field events, notes, and funnel

1. Write failing tests for check-in distance quarantine/manual source, guarded feedback delegation, free-pin tag/schema/history/50 m link, and atomic persistence.
2. Write failing funnel migration, call outcome, callback resurfacing, progressive BANT lock, score thresholds, probable-answer labels, and contact-window tests.
3. Implement one append-only event service with idempotency and explicit evidence status; adapt valid field outcomes to `feedback.append_feedback`.
4. Wire Action Bar, check-in, pin gestures, Call Mode, BANT form, timeline, and manager live summaries.
5. Version `OUTCOME_TAXONOMY.md` and add a migration command/receipt.

Checkpoint receipt: state-transition payloads; quarantined mismatch; manual fallback; note history; callback due-day; BANT 0/6/9/12 boundaries; old suite/demo.

## Checkpoint C — Non-blocking integrations and protection

1. Write failing tests for queue-before-send, Sheets event/note destinations, transient failure, idempotent flush, CRM push/pull protocol, SMTP queue, auth, CSRF, and conflict matching/exclusion.
2. Implement generic HTTPS JSON/Google webhook transport, HubSpot/Salesforce adapters, SMTP adapter, and independent JSONL queues. Never log secrets.
3. Add first-launch local auth bootstrap into ignored `.env`; keep prototype reps fallback read-only.
4. Add protected-relationship import with strict columns, normalization, local hashing, audit log, and route/call suppression.
5. Expose queue/status/funnel/velocity/calibration/attribution in manager/admin APIs and UI.

Checkpoint receipt: credentialed local mock server, forced offline queue, successful flush, auth denial/success, protected exclusion, secret scan, old suite/demo.

## Checkpoint D — Data completion and accuracy controls

1. Write failing enrichment merge tests proving only nonblank, source-attributed, lawful business contact fields are accepted and baseline rows never overwritten without provenance.
2. Mine deeper existing OSM tags first; research official/BIA/municipal sources for the remaining contact/municipality gaps; snapshot/register/fallback or disclose each failed source after two attempts.
3. Add per-city address quality, closure verification queue, vacancy discovery verdict, effective dates, and stale-source health checks.
4. Add pilot preregistration, measured-versus-assumed manager fields, holdout suppression, >=200 real-outcome calibration activation, and challenger gate receipts.
5. Regenerate canonical v6 outputs only through the engine, never by editing snapshots in place.

Checkpoint receipt: fill-rate before/after; coverage/freshness matrix; stale alert fixture; closure/address reports; calibration boundary and holdout tests; old suite/demo.

## Checkpoint E — Acceptance and hostile audit

1. Run every acceptance test, privacy audit, reproducibility comparison, workbook/XML verification, performance benchmark, offline browser smoke, and clean-room setup.
2. Perform up to three red-team rounds against probability honesty, leakage, action dead ends, field friction, privacy, and source legality; fix the top three material defects per round.
3. Update architecture, methodology, compliance, taxonomy, operator guide, runbook, disclosures, decisions, README, receipts index, and final report.
4. Confirm no production secret, cache junk, sidecar, TODO/FIXME, or unintended generated diff; preserve the pre-v6 stashes.
5. Commit only after the v6 branch is clean and final receipts agree with the exact committed inputs.
