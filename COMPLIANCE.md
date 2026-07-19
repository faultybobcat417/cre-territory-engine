# Compliance and Attribution Register

| Source | Licence/terms status | Decision | Required attribution | Output location |
|---|---|---|---|---|
| OpenStreetMap | ODbL 1.0 | INGEST named business locations/geography | OpenStreetMap contributors + ODbL link | Map footers, source URLs, disclosures |
| City of Toronto Open Data | Open Government Licence - Toronto | INGEST CKAN licences, permits, TTC GTFS | Toronto licence statement/link | Register, receipts, workbook URLs |
| City of Hamilton Open Data | Municipal open-data terms | INGEST permits and HSR GTFS; expose staleness | City source/terms | Register, receipts, workbook URLs |
| City of Mississauga | Published municipal terms | INGEST permits, eateries, roads, MiWay GTFS | City source/terms | Maps/workbook/receipts |
| City of Brampton GeoHub | Municipal open-data policy | INGEST official cached permit CSV | City source/policy | Maps/workbook/receipts |
| Statistics Canada business counts | Statistics Canada Open Licence | DEFER download; calibration only | Statistics Canada if used | Discovery only |
| CMHC HMIP | Terms vary by table | DEFER; context research only | Per selected table | Discovery only |
| Vaughan/Markham/Tier-2 municipal portals | No accepted location-level bulk feed/licence in this run | DEFER portal content; OSM fallback | N/A until accepted | Coverage blind spots |
| CoStar, LoopNet, MPAC, Teranet | Paid/licensed or restricted | DEFER-LICENSED; no extraction | Contract-specific | Disclosures only |

Privacy controls:

- Toronto `Client Name`, business phone, and extension are excluded at normalization.
- Person/applicant/builder fields are not ingested from Hamilton.
- Explicit honorific/name forms are excluded before scoring/export. `privacy_audit.py` scans every CSV output for person-source columns and name patterns.
- Feedback stores business/location IDs and boolean funnel events, never a decision-maker name.
- Lease expiry is business tenancy data accepted only as `FIELD_OBSERVED` and never paired with a person's name.

`verify_outputs.py` requires OSM attribution, online satellite-provider code, and source URLs. `privacy_audit.py` is a separate hard gate.
