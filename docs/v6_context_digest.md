# v6 Gate 0 — Context Digest and Steering Measurements

Measured 2026-07-19 from `outputs/2026-07-19/candidates.csv`, the complete privacy-filtered v5 candidate export. Empty strings, not pandas null coercion, define a missing contact field.

## Steering measurements

| Measurement | Filled | Universe | Fill rate |
|---|---:|---:|---:|
| Phone | 8,574 | 34,173 | 25.0900% |
| Website | 8,089 | 34,173 | 23.6707% |

Phone coverage is below the prompt's 30% trigger. Therefore lawful contact enrichment is the top v6 data priority after the Terminal's minimum operational shell is testable. No phone or website will be inferred.

| Municipality | Candidates | Coverage verdict |
|---|---:|---|
| Ajax | 0 | blind spot |
| Barrie | 639 | accepted |
| Brampton | 1,434 | accepted |
| Burlington | 0 | blind spot |
| Guelph | 0 | blind spot |
| Hamilton | 2,165 | accepted; permit freshness gap remains |
| Kitchener | 1,313 | accepted |
| London | 0 | blind spot |
| Markham | 1,148 | accepted |
| Mississauga | 3,982 | accepted; licence freshness gap remains |
| Niagara Falls | 459 | accepted |
| Oakville | 877 | accepted |
| Oshawa | 0 | blind spot |
| Peterborough | 0 | blind spot |
| Pickering | 0 | blind spot |
| Toronto | 19,339 | accepted |
| Vaughan | 1,954 | accepted |
| Waterloo | 863 | accepted |
| Whitby | 0 | blind spot |
| **Total** | **34,173** | **11/19 nonzero** |

### Phase T status at the gate

| Capability | Measured status | Evidence |
|---|---|---|
| Map Check-in button with automatic GPS | Does not exist | `quick_log.py` accepts optional coordinates at the CLI and `feedback.py` validates coordinate shape, but no browser action, geolocation capture, 500 m mismatch check, or manual-source label exists. |
| Pin drop with persistent history | Does not exist | The online v5 map has browser-local drawing/notes and `notes.py` stores one string per OSM ID. There is no free-coordinate note schema, tag/history, double-click/long-press workflow, or <50 m link. |
| Google Sheets event sync | Does not exist | `gspread_sync.py` is an operator-invoked full Leads worksheet replacement. It has no `LIVE_TRACKING`, `NOTES`, offline queue, event append, or flush behavior. |

## Current architecture

The existing CLI loads immutable CSV snapshots and YAML configuration, computes spatial and municipal signals with pandas/numpy/scikit-learn, scores five deal engines through six configured families, applies privacy/eligibility/concentration guards, routes a daily ten, and writes CSV/XLSX/maps/ICS/SQLite history plus manifests. Feedback is a guarded append-only CSV path with quarantine and minimum-sample learning. Calibration, attribution, health, privacy, and clean-room verification are separate fail-loud commands.

The Terminal will wrap those contracts rather than replace them. A Python-standard-library threaded HTTP server avoids a new runtime framework, npm, and CDN. It will load the 34,173-row candidate export and compact evidence snapshot into memory once, keep table pagination/filtering server-authoritative, use local vendored Leaflet for map interaction, and delegate writes to a tested event service that calls the existing guarded feedback append.

## Principal risks and controls

1. **Privacy:** standard business-card fields only; no scraped individual names, client uploads hashed/matched locally, protected relationships excluded from routes and rep views.
2. **Probability overclaiming:** v1 values labelled `HEURISTIC`; >=200 real, time-split, non-quarantined outcomes required before a calibrated label.
3. **Performance:** no 34k DOM-marker loop; bounded map-point API, canvas rendering, server pagination, deterministic timing receipt on this Mac.
4. **State corruption:** append-only JSONL event stores, atomic JSON note writes, idempotency keys, queue-before-network sync, and quarantined impossible check-ins.
5. **Source legality/freshness:** official/open sources only, source/terms/retrieval receipts, no cached satellite redistribution without a licensed tile package, stale alerts remain visible.
6. **External integrations:** optional and non-blocking; missing credentials queue locally. Mock endpoint receipts prove protocol behavior but are not claimed as production account sync.
7. **Scope pressure:** acceptance requirements are implemented behind narrow service contracts; unresolved external evidence is disclosed, never represented by placeholders.

## Gate 0 receipt

```text
path=outputs/2026-07-19/candidates.csv
rows=34173
phone_filled=8574 phone_fill_pct=25.0900
website_filled=8089 website_fill_pct=23.6707
municipality_nonzero=11 municipality_configured=19
phase_t_checkin=false phase_t_pin_drop=false phase_t_sheets_events=false
steering=CONTACT_ENRICHMENT_TOP_DATA_PRIORITY
```
