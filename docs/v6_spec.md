# v6 Gate 1 — Acceptance-Mapped Specification

Status values are `PASS`, `PARTIAL`, `PENDING`, or `BLOCKED_EXTERNAL`. A line becomes `PASS` only when its receipt is linked. Initial self-grade at Gate 1: **1/17 PASS**; this is a build contract, not a completion claim.

| # | Acceptance line | Executable specification | Initial status | Required receipt |
|---:|---|---|---|---|
| 1 | Baseline green; Gate 0 reported | Untouched v5 full suite and demo exit zero; publish phone/site/city/Phase-T measurements. | PASS | `receipts/v6_step0.md`, `docs/v6_context_digest.md` |
| 2 | `./terminal.sh`; offline; no CDN/build | One command starts localhost and opens browser; all UI/runtime assets local; offline fixture blocks network and completes health→table→dossier→action. | PENDING | launch/offline test + dependency grep |
| 3 | 34k table; server filters; <2 s | API reports >=34,000 total and paginates/sorts/filters deal type/category/confidence/verification/municipality/BANT; p95 local response <2 s. | PENDING | `receipts/terminal_performance.json` |
| 4 | Dossier evidence for 3 samples | Each dossier returns family contributions, source evidence, expiry timeline/state, INTEL, history, notes, market context, and why-today. | PENDING | three sanitized JSON excerpts |
| 5 | CALL MODE end to end | Ranked by heuristic P(close); tel URI; accepted outcomes timestamp through guarded path; callbacks due today resurface deterministically. | PENDING | call workflow test/JSONL excerpt |
| 6 | Progressive BANT | BANT write rejected before `dm_conversation`; unlocked afterward; four 0–3 values produce 0–12 and pursue/develop/nurture; probable signal answers labelled for confirmation. | PENDING | transition/score test |
| 7 | P(close) everywhere, HEURISTIC | Table, map point/popup, dossier, and call list return/display `P(close) … HEURISTIC`; EV uses configured assumed mandate value. | PENDING | API/UI grep and sample payloads |
| 8 | Contact enrichment | Because baseline phone fill is 25.09%, lawful sources are mined and a before/after row-level, source-attributed receipt published; no inference. | PENDING | enrichment receipt + source register |
| 9 | Check-in GPS/mismatch/manual | Browser geolocation adds timestamp; valid quick outcomes only; >500 m retained but quarantined; denied/unavailable GPS requires explicit `location_source=manual`. | PENDING | three-path test |
| 10 | Pin note/history/link | Double-click and long-press invoke note action; tagged coordinate note persists atomically; nearest business within 50 m links; full timestamp order exposed. | PENDING | persistence/link/history test |
| 11 | Sheets live and queue/flush | Credential/webhook config appends events to `LIVE_TRACKING` and notes to `NOTES`; missing/network failure queues JSONL before returning; flush idempotently drains on success. | PENDING | local credentialed mock + offline queue receipt |
| 12 | Coverage/freshness | Eight blind spots have nonzero accepted snapshots or remain individually disclosed after attempts; Hamilton/Mississauga effective-date facts shown; configurable stale alert fires. | PENDING | coverage matrix + killed-freshness test |
| 13 | Pilot/calibration/holdout | Pre-register 90-day pilot before outcome capture; manager exposes counts and honest state; >=200 gate only; config can suppress engine ranking in designated holdouts. | PENDING | `docs/PILOT.md` + gate/holdout tests |
| 14 | CRM/email/auth/secrets | CRM and SMTP adapters queue before I/O and flush idempotently; local password auth active; `.env` ignored; secret-pattern scan clean. Production accounts remain credential-dependent. | PENDING | mock protocol/queue/auth tests + grep |
| 15 | Conflict protection | Uploaded business IDs/domains/normalized company+address become protected; match excluded from route/call list and marked only for authorized manager view. | PENDING | upload→flag→exclusion test |
| 16 | Privacy/compliance/no placeholders | Existing and new privacy gates pass, docs name allowed fields/retention, no TODO/FIXME/fake implementation tokens in shipped code. `UNAVAILABLE_NEUTRAL` remains a governed state. | PENDING | privacy tests + scoped grep |
| 17 | Reproducibility/clean room/all tests | Same input/seed yields identical scored IDs/scores; every old/new test green; setup/demo/Terminal smoke work from clean clone/venv. | PENDING | final suite + clean-room receipt |

## Non-functional contract

- Local-only bind defaults to `127.0.0.1`; authenticated multi-rep access requires explicit opt-in and secrets.
- No request body may select an arbitrary filesystem path or shell command.
- State-changing requests require authentication and a same-origin anti-CSRF token.
- All model coefficients, thresholds, category contact windows, mandate values, and integration destinations are configured and validated.
- Client-visible state distinguishes `REAL`, `MEASURED`, `ASSUMED`, `HEURISTIC`, `SIMULATED`, and `INCOMPLETE`.
- Existing `run.py`, `daily_update.sh`, `demo.sh`, and workbook/map contracts remain compatible.
