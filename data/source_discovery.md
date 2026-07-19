# v3 Source Discovery Register

Research used primary municipal catalogs and services. A source appears in production only when rows, access method, and receipt are reproducible. “Researched” does not mean “ingested.”

| Source | Official endpoint/page | Access | Status and reason |
|---|---|---|---|
| Mississauga Issued Building Permits | https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/Issued_Building_Permits/FeatureServer/0 | Catalog item `978ce8c2c5844486b5d768420fa9c72d`; ArcGIS POST ID batches | Used: 6,000 rows since 2025-01-01. |
| Mississauga Licensed Eateries | https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/Mississauga_Licensed_Eateries/FeatureServer/0 | Official ArcGIS FeatureServer | Used: 2,225 rows; modified 2019-08-27, so stale. |
| Mississauga Street Centrelines | https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/StreetCentreline/FeatureServer/0 | Official ArcGIS FeatureServer | Used: 5,284 selected highway/major/minor/ramp rows. |
| Brampton Building Permits production REST | https://maps1.brampton.ca/arcgis/rest/services/BuildingPermit/Building_Permits/FeatureServer/0 | Official FeatureServer | Rejected for this fetch after repeated timeouts; no partial rows accepted. |
| Brampton Building Permits GeoHub download | https://geohub.brampton.ca/api/download/v1/items/f1c647c68b0f429a8575f200a803bce8/csv?layers=0 | Official GeoHub cached CSV; date filter applied locally | Used: 16,702 rows since 2025-01-01. Dataset: https://geohub.brampton.ca/datasets/brampton::building-permits |
| Brampton business-licence lists | https://www.brampton.ca/EN/Business/Licensing/Pages/Licensed-Auto-Service-Stations.aspx | Public weekly SharePoint-backed list pages | Not ingested: no stable, complete machine-readable licence feed established. |
| Mississauga planning/open-data page | https://www.mississauga.ca/our-organization/data-and-maps/city-planning-data/ | Catalog/API discovery | Used to identify and verify City datasets. |
| Brampton open-data page | https://www.brampton.ca/EN/City-Hall/Access-Privacy/pages/open-data.aspx | Official open-data statement | Reviewed for reuse context. |
| Mississauga terms | https://www.mississauga.ca/file/COM/CityOfMississaugaTermsOfUse.pdf | Official terms PDF | Reviewed; source URLs and attribution retained. |
| Leaflet.draw 1.0.4 | https://leaflet.github.io/Leaflet.draw/docs/leaflet-draw-latest.html | Official docs | Used only in optional online map. |
| Esri World Imagery | https://developers.arcgis.com/esri-leaflet/maps/display-multiple-basemap-layers/ | Official developer docs | Used only online with attribution; tiles are not bundled/cached. |

The v3 municipal fetch writes new dated files only and never edits `data/snapshot_demo.csv`. Permit statuses describe permit workflow, not business operation. Future OSM `disused`/`vacant` tags are labelled `possibly_closed` and still require field verification.
