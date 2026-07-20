"""City of Toronto CKAN business-licence adapter."""

from __future__ import annotations

import io
from typing import Any, Mapping

import pandas as pd

from .base import MunicipalityAdapter, NORMALIZED_COLUMNS, utc_now
from network_resilience import ResilientHTTPClient


LICENCES_URL = (
    "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/"
    "57b2285f-4f80-45fb-ae3e-41a02c3a137f/resource/"
    "54bddc5e-92d9-4102-89c1-43e82f8f4d2d/download/business-licences-data.csv"
)
DATASET_PAGE = "https://open.toronto.ca/dataset/municipal-licensing-and-standards-business-licences-and-permits/"
TERMS_URL = "https://open.toronto.ca/open-data-licence/"
USER_AGENT = "CRE-Territory-Engine/5.0 (municipal open-data client)"


def clean(value: Any) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").strip().split())


def category(raw: Any) -> str:
    value = clean(raw).casefold()
    if any(token in value for token in ("eating", "food", "cafe", "restaurant", "refreshment")):
        return "food_service"
    if any(token in value for token in ("retail", "store", "vendor", "market")):
        return "retail"
    if any(token in value for token in ("medical", "health", "clinic")):
        return "medical"
    if any(token in value for token in ("warehouse", "industrial")):
        return "industrial/warehouse"
    return "services"


class TorontoAdapter(MunicipalityAdapter):
    municipality = "Toronto"
    adapter_name = "toronto_ckan_business_licences_v1"

    def fetch_normalized(
        self, snapshot_date: str, network_settings: Mapping[str, Any]
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        fetched_at = utc_now()
        client = ResilientHTTPClient(network_settings)
        response = client.request(
            "GET", LICENCES_URL, timeout=180, headers={"User-Agent": USER_AGENT}
        )
        raw = pd.read_csv(io.BytesIO(response.content), dtype=str, keep_default_na=False, low_memory=False)
        required = {
            "Category",
            "Licence No.",
            "Operating Name",
            "Issued",
            "Licence Address Line 1",
            "Licence Address Line 2",
            "Licence Address Line 3",
            "Cancel Date",
            "Last Record Update",
        }
        missing = sorted(required.difference(raw.columns))
        if missing:
            raise RuntimeError(f"Toronto licence CSV schema changed; missing {missing}")
        # Cancelled licences are retained by the source for audit history. They
        # are not current business candidates. Individual licensee/client and
        # phone fields are deliberately never copied into the normalized frame.
        raw = raw[
            raw["Cancel Date"].astype(str).str.strip().eq("")
            & raw["Operating Name"].astype(str).str.strip().ne("")
        ].copy()
        address = (
            raw[["Licence Address Line 1", "Licence Address Line 2", "Licence Address Line 3"]]
            .apply(lambda row: ", ".join(clean(value) for value in row if clean(value)), axis=1)
        )
        rows = []
        for record, full_address in zip(raw.to_dict(orient="records"), address, strict=True):
            licence_no = clean(record["Licence No."])
            rows.append(
                {
                    "municipal_id": f"toronto-licence-{licence_no}",
                    "municipality": self.municipality,
                    "record_type": "business_licence",
                    "business_name": clean(record["Operating Name"]),
                    "canonical_category": category(record["Category"]),
                    "address": full_address,
                    "postal_code": clean(record["Licence Address Line 3"]).upper(),
                    "status": "active_in_published_file",
                    "event_date": clean(record["Issued"]),
                    "expiry_date": "",
                    "description": clean(record["Category"]),
                    "lat": None,
                    "lon": None,
                    "source_dataset": "Toronto MLS Business Licences and Permits",
                    "source_url": DATASET_PAGE,
                    "source_terms_url": TERMS_URL,
                    "source_modified_at": clean(record["Last Record Update"]),
                    "fetched_at": fetched_at,
                    "source_reliability": 0.93,
                    "privacy_status": "business_operating_name_only",
                }
            )
        frame = pd.DataFrame(rows, columns=NORMALIZED_COLUMNS)
        return frame, {
            "url": LICENCES_URL,
            "dataset_page": DATASET_PAGE,
            "http_status": response.status_code,
            "bytes": len(response.content),
            "etag": response.headers.get("ETag", ""),
            "last_modified": response.headers.get("Last-Modified", ""),
            "source_rows": int(len(pd.read_csv(io.BytesIO(response.content), usecols=["Licence No."]))),
            "accepted_active_business_rows": int(len(frame)),
            "excluded_fields": ["Client Name", "Business Phone", "Business Phone Ext."],
            "network_receipts": client.receipts,
        }


ADAPTER = TorontoAdapter()
