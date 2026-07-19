# Operator Guide

## v5 day in the life

1. Run `./daily_update.sh` before the field day and open the generated workbook.
2. Start with overdue follow-ups at the top of WEEK_PLAN, then use ROUTE for the numbered ten.
3. Read INTEL's business-specific strongest signal, biggest gap, chain playbook, permit/date, and research checklist. Research steps are prompts, not collected facts.
4. Use the offline map without network; enable the canvas universe only when exploring. The separate online map requires internet for Esri imagery.
5. At the stop, verify the operating business and ask for the role controlling property decisions. Do not record a person's name.
6. In FEEDBACK record the ordered funnel booleans, outcome, follow-up date, and lease expiry only when actually learned. Mark `FIELD_OBSERVED`; rehearsal rows must be `SIMULATED_DEMO`.
7. At day end run the timeline/health commands in RUNBOOK. Manager rollup shows funnel, velocity assumptions, leaderboard, and quarantined review queue.

The CANDIDATES sheet is the complete scored universe and shows expected value, risk-adjusted score, uncertainty, eligibility, route flags, transit, vacancy status, expiry, chain basis, and sources. Low or zero score does not mean "bad business"; it means low priority under current evidence and weights.

## Run the day

1. Open `config.yaml` in any text editor.
2. Change `date`, `representative`, and `start_location` if needed.
3. Review municipalities, travel radius, asset classes, opportunity types, exclusions, previously visited names, and minimum confidence.
4. Save the file and run `.venv/bin/python run.py --config config.yaml` from the project folder.
5. Open `outputs/<date>/daily_list.xlsx` and `daily_map.html`; use `daily_map_online.html` only when internet access and satellite imagery are appropriate.

The run stops instead of inventing rows if fewer than 10 candidates survive. Its error names the lowest-count filtering stage. Widen the radius, lower the confidence threshold, or revise a genuine exclusion only when commercially appropriate.

## Read the field sheet

- `route position` is the efficient stop sequence from the configured start.
- `priority score` is the commercial objective value after travel penalty; it is not a conversion probability.
- `most-likely opportunity type` is the highest of Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant.
- `confidence` combines signal agreement, snapshot freshness, OSM reliability, and signal availability. It does not mean the CRE need is confirmed.
- `reasons` decomposes the objective into P(need), P(reach), value, urgency, and travel.
- `signals/evidence` labels measured fields, proxies, inference, and the unreliable OSM-edit recency signal.
- `uncertainty/warning` states what must be verified during the visit.

The offline map shows embedded route and representative-territory geometry without tiles. Saved location notes come from `data/location_notes.json`; add one with `.venv/bin/python notes.py <osm-id> "note"` and rerun. The online map loads Esri World Imagery and Leaflet.draw, can create/edit polygons, stores polygon notes in browser local storage, and imports/exports GeoJSON. It is not turn-by-turn navigation.

## Import into Google Sheets

1. In Google Sheets, choose **File → Import → Upload**.
2. Upload `daily_list.xlsx`.
3. Choose **Create new spreadsheet** to preserve `ROUTE`, `SCHEDULE`, `WEEK_PLAN`, `LEADS`, and `FEEDBACK`.
4. Confirm frozen headers, filters, confidence colours, feedback dropdowns, and no formula-error cells.

No Google credentials are needed. The local `.xlsx` remains the auditable source artifact.

## Record outcomes

The `FEEDBACK` tab contains the same fields as `feedback.py`. Use lowercase `true` or `false` for Boolean outcomes and select an evidence status:

- `FIELD_OBSERVED` for genuine rep observations.
- `SIMULATED_DEMO` only for a rehearsal; never mix rehearsal rows into production learning.

For local entry, run `.venv/bin/python feedback.py --config config.yaml` and answer the prompts. If outcomes were logged in Google Sheets, export only the `FEEDBACK` tab as CSV, verify its header against `data/feedback_log.csv`, keep a backup, and replace that file before the next run.

For a quick field outcome: `.venv/bin/python quick_log.py 3 not_home --notes "return Tuesday"`. Valid outcomes are `completed`, `not_home`, `missed_visit`, `follow_up`, and `declined`. Quick-log creates a configured follow-up due date. Non-quarantined missed/not-home stops can resurface in the next generated week plan. Use `.venv/bin/python timeline.py` to rebuild the chronological interaction CSV.

Feedback with an invalid/future timestamp, rapid repeat, implausible all-true pattern, or invalid/partial check-in coordinates is retained with `quarantined=true`, `manager_review=required`, and a reason. Quarantined rows cannot affect learning or exclusions. Review the raw observation before correcting or re-entering it.

## Schedule, calendar, territories, and CRM

- `day_schedule.csv` has travel minutes, arrivals, departures, dwell, lunch handling, and `within_workday`.
- Import `daily_route.ics` only after checking dates/times; events use America/Toronto.
- `week_plan.csv` has five business days and marks resurfaced misses.
- `territory_assignments.csv` balances 25 candidates to each of two reps; `territories.geojson` is editable planning geometry.
- `leads_export.csv` uses common CRM fields and only public location data. Blank website/phone means unavailable. Optional `gspread_sync.py` needs an explicit spreadsheet ID, installed `gspread`, and credentials; otherwise it exits with `SYNC SKIPPED`.

## Exclusions and repeat coverage

- `previously_visited` and `excluded_businesses` match names without case sensitivity.
- `excluded_osm_ids` is safer where two branches share a name.
- Recently visited OSM records are suppressed for `visited_cooldown_days`.
- Repeated incorrect recommendations are removed after `incorrect_exclusion_threshold`.
- Do not add a business solely because a rep dislikes the route; record a specific failure reason so the learning audit remains interpretable.

## Refresh and stale data

The committed snapshot is the daily fallback. `run_manifest.json` reports stale/degraded sources. `fail_on_stale_snapshot: true` converts the configured age limit into a hard stop. A data refresh is an intentional online maintenance action using `.venv/bin/python fetch_data.py`; it is never part of the field-day run.

Do not trust a recommendation as proof of ownership, lease timing, vacancy, seller motivation, or decision-maker identity. Confirm those facts in person and record the outcome.
