# Operator Guide

## Run the day

1. Open `config.yaml` in any text editor.
2. Change `date`, `representative`, and `start_location` if needed.
3. Review municipalities, travel radius, asset classes, opportunity types, exclusions, previously visited names, and minimum confidence.
4. Save the file and run `.venv/bin/python run.py --config config.yaml` from the project folder.
5. Open `outputs/<date>/daily_list.xlsx` and `daily_map.html`.

The run stops instead of inventing rows if fewer than 10 candidates survive. Its error names the lowest-count filtering stage. Widen the radius, lower the confidence threshold, or revise a genuine exclusion only when commercially appropriate.

## Read the field sheet

- `route position` is the efficient stop sequence from the configured start.
- `priority score` is the commercial objective value after travel penalty; it is not a conversion probability.
- `most-likely opportunity type` is the highest of Buyer, Seller, Investor, Leasing — Landlord, and Leasing — Tenant.
- `confidence` combines signal agreement, snapshot freshness, OSM reliability, and signal availability. It does not mean the CRE need is confirmed.
- `reasons` decomposes the objective into P(need), P(reach), value, urgency, and travel.
- `signals/evidence` labels measured fields, proxies, inference, and the unreliable OSM-edit recency signal.
- `uncertainty/warning` states what must be verified during the visit.

The map is deliberately an offline geometry view. It shows relative position and route order without downloading tiles. Use a normal navigation app separately for turn-by-turn instructions and current road conditions.

## Import into Google Sheets

1. In Google Sheets, choose **File → Import → Upload**.
2. Upload `daily_list.xlsx`.
3. Choose **Create new spreadsheet** to preserve both `ROUTE` and `FEEDBACK` tabs.
4. Confirm the frozen header, filters, confidence colours, and feedback dropdowns.

No Google credentials are needed. The local `.xlsx` remains the auditable source artifact.

## Record outcomes

The `FEEDBACK` tab contains the same fields as `feedback.py`. Use lowercase `true` or `false` for Boolean outcomes and select an evidence status:

- `FIELD_OBSERVED` for genuine rep observations.
- `SIMULATED_DEMO` only for a rehearsal; never mix rehearsal rows into production learning.

For local entry, run `.venv/bin/python feedback.py --config config.yaml` and answer the prompts. If outcomes were logged in Google Sheets, export only the `FEEDBACK` tab as CSV, verify its header against `data/feedback_log.csv`, keep a backup, and replace that file before the next run.

## Exclusions and repeat coverage

- `previously_visited` and `excluded_businesses` match names without case sensitivity.
- `excluded_osm_ids` is safer where two branches share a name.
- Recently visited OSM records are suppressed for `visited_cooldown_days`.
- Repeated incorrect recommendations are removed after `incorrect_exclusion_threshold`.
- Do not add a business solely because a rep dislikes the route; record a specific failure reason so the learning audit remains interpretable.

## Refresh and stale data

The committed snapshot is the daily fallback. `run_manifest.json` reports stale/degraded sources. `fail_on_stale_snapshot: true` converts the configured age limit into a hard stop. A data refresh is an intentional online maintenance action using `.venv/bin/python fetch_data.py`; it is never part of the field-day run.

Do not trust a recommendation as proof of ownership, lease timing, vacancy, seller motivation, or decision-maker identity. Confirm those facts in person and record the outcome.
