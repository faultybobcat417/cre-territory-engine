"""City of Hamilton official ArcGIS permit adapter."""

from __future__ import annotations

from typing import Any, Mapping

import pandas as pd

from .base import MunicipalityAdapter, NORMALIZED_COLUMNS, utc_now
from network_resilience import ResilientHTTPClient


LAYER_URL = (
    "https://services.arcgis.com/rYz782eMbySr2srL/arcgis/rest/services/"
    "Building_and_Demolition_Permits_2017_to_Present/FeatureServer/6"
)
DATASET_PAGE = "https://open.hamilton.ca/datasets/12c2ec7de2d3458c861c699dd724f337"
TERMS_URL = "https://www.hamilton.ca/city-council/data-maps/open-data"
USER_AGENT = "CRE-Territory-Engine/5.0 (municipal open-data client)"


def clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").strip().split())


def date(value: Any) -> str:
    parsed = pd.to_datetime(value, unit="ms", utc=True, errors="coerce")
    return "" if pd.isna(parsed) else parsed.date().isoformat()


def category(raw: Any) -> str:
    value = clean(raw).casefold()
    if any(token in value for token in ("industrial", "warehouse", "factory")):
        return "industrial/warehouse"
    if any(token in value for token in ("restaurant", "food")):
        return "food_service"
    if any(token in value for token in ("medical", "clinic", "hospital")):
        return "medical"
    if any(token in value for token in ("retail", "mercantile")):
        return "retail"
    if "office" in value:
        return "office"
    return "other_commercial"


class HamiltonAdapter(MunicipalityAdapter):
    municipality = "Hamilton"
    adapter_name = "hamilton_arcgis_building_permits_v1"

    def fetch_normalized(
        self, snapshot_date: str, network_settings: Mapping[str, Any]
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        fetched_at = utc_now()
        client = ResilientHTTPClient(network_settings)
        metadata = client.request(
            "GET", LAYER_URL, params={"f": "json"}, timeout=60, headers={"User-Agent": USER_AGENT}
        )
        meta = metadata.json()
        object_ids_response = client.request(
            "GET",
            f"{LAYER_URL}/query",
            params={"f": "json", "where": "1=1", "returnIdsOnly": "true"},
            timeout=90,
            headers={"User-Agent": USER_AGENT},
        )
        object_ids = sorted(object_ids_response.json().get("objectIds") or [])
        features: list[dict[str, Any]] = []
        page_size = min(int(meta.get("maxRecordCount") or 2000), 2000)
        for offset in range(0, len(object_ids), page_size):
            response = client.request(
                "POST",
                f"{LAYER_URL}/query",
                data={
                    "f": "json",
                    "objectIds": ",".join(str(value) for value in object_ids[offset : offset + page_size]),
                    "outFields": "*",
                    "returnGeometry": "false",
                },
                timeout=120,
                headers={"User-Agent": USER_AGENT},
            )
            payload = response.json()
            if "error" in payload:
                raise RuntimeError(f"Hamilton ArcGIS query error: {payload['error']}")
            features.extend(payload.get("features") or [])
        if len(features) != len(object_ids):
            raise RuntimeError(f"Hamilton ArcGIS row mismatch: {len(features)}/{len(object_ids)}")
        rows = []
        for feature in features:
            record = feature["attributes"]
            permit_id = clean(record.get("PERMITNUMBER")) or str(record["OBJECTID"])
            permit_class = clean(record.get("PERMITCLASS"))
            rows.append(
                {
                    "municipal_id": f"hamilton-permit-{permit_id}",
                    "municipality": self.municipality,
                    "record_type": "building_permit",
                    "business_name": "",
                    "canonical_category": category(permit_class),
                    "address": ", ".join(
                        value
                        for value in (
                            clean(record.get("ORIGINALADDRESS1")),
                            clean(record.get("ORIGINALADDRESS2")),
                            clean(record.get("ORIGINALCITY")),
                            clean(record.get("ORIGINALSTATE")),
                        )
                        if value
                    ),
                    "postal_code": clean(record.get("ORIGINALZIP")).upper(),
                    "status": clean(record.get("STATUSCURRENT")),
                    "event_date": date(record.get("ISSUEDDATE")),
                    "expiry_date": "",
                    "description": " | ".join(
                        value
                        for value in (
                            permit_class,
                            clean(record.get("WORKCLASS")),
                            clean(record.get("DESCRIPTION")),
                        )
                        if value
                    ),
                    "lat": None,
                    "lon": None,
                    "source_dataset": "Hamilton Building and Demolition Permits 2017 to Present",
                    "source_url": DATASET_PAGE,
                    "source_terms_url": TERMS_URL,
                    "source_modified_at": date((meta.get("editingInfo") or {}).get("lastEditDate")),
                    "fetched_at": fetched_at,
                    "source_reliability": 0.93,
                    "privacy_status": "no_person_fields_ingested",
                }
            )
        return pd.DataFrame(rows, columns=NORMALIZED_COLUMNS), {
            "url": LAYER_URL,
            "dataset_page": DATASET_PAGE,
            "http_status": metadata.status_code,
            "source_rows": len(object_ids),
            "accepted_rows": len(rows),
            "excluded_fields": [],
            "latest_issued_date": max((row["event_date"] for row in rows), default=""),
            "network_receipts": client.receipts,
        }


ADAPTER = HamiltonAdapter()
