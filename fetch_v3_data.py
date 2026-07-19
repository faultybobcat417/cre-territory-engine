#!/usr/bin/env python3
"""Fetch dated municipal permit/licence records and Mississauga road support data.

This patch deliberately never reads from or writes to ``data/snapshot_demo.csv``.
Every accepted row is returned by an official municipal endpoint and carries its
own source URL and retrieval timestamp.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import requests


USER_AGENT = "CRE-Territory-Engine/3.0 (educational prototype; municipal open-data client)"
MISSISSAUGA_PERMITS = (
    "https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/"
    "Issued_Building_Permits/FeatureServer/0"
)
BRAMPTON_PERMITS = (
    "https://maps1.brampton.ca/arcgis/rest/services/BuildingPermit/"
    "Building_Permits/FeatureServer/0"
)
BRAMPTON_PERMITS_CSV = (
    "https://geohub.brampton.ca/api/download/v1/items/"
    "f1c647c68b0f429a8575f200a803bce8/csv?layers=0"
)
BRAMPTON_PERMITS_PAGE = "https://geohub.brampton.ca/datasets/brampton::building-permits"
MISSISSAUGA_LICENCES = (
    "https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/"
    "Mississauga_Licensed_Eateries/FeatureServer/0"
)
MISSISSAUGA_ROADS = (
    "https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/"
    "StreetCentreline/FeatureServer/0"
)
MISSISSAUGA_TERMS = "https://www.mississauga.ca/file/COM/CityOfMississaugaTermsOfUse.pdf"
BRAMPTON_POLICY = "https://www.brampton.ca/EN/City-Hall/Access-Privacy/pages/open-data.aspx"
ARCGIS_TIMEOUT_SECONDS = 90
MUNICIPAL_COLUMNS = [
    "municipal_id",
    "municipality",
    "record_type",
    "business_name",
    "address",
    "postal_code",
    "status",
    "event_date",
    "expiry_date",
    "description",
    "lat",
    "lon",
    "source_dataset",
    "source_url",
    "source_terms_url",
    "source_modified_at",
    "fetched_at",
    "source_reliability",
    "is_closed_signal",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def text(value: Any) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").strip().split())


def epoch_date(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)) and not pd.isna(value):
        parsed = pd.to_datetime(value, unit="ms", utc=True, errors="coerce")
    else:
        parsed = pd.to_datetime(value, utc=True, errors="coerce")
    return "" if pd.isna(parsed) else parsed.date().isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def layer_metadata(session: requests.Session, layer_url: str) -> dict[str, Any]:
    response = session.get(
        layer_url,
        params={"f": "json"},
        headers={"User-Agent": USER_AGENT},
        timeout=ARCGIS_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        raise RuntimeError(f"ArcGIS metadata error for {layer_url}: {payload['error']}")
    return payload


def arcgis_features(
    session: requests.Session,
    layer_url: str,
    *,
    where: str,
    out_fields: str = "*",
    return_geometry: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metadata = layer_metadata(session, layer_url)
    # Keep object-ID URLs below common proxy limits and keep Brampton's live
    # service query workload bounded; advertised record limits are not a
    # reliable safe batch size for geometry-heavy layers.
    page_size = min(int(metadata.get("maxRecordCount") or 400), 400)
    id_payload: dict[str, Any] = {}
    for attempt in range(3):
        id_response = session.get(
            f"{layer_url}/query",
            params={"f": "json", "where": where, "returnIdsOnly": "true"},
            headers={"User-Agent": USER_AGENT},
            timeout=ARCGIS_TIMEOUT_SECONDS,
        )
        if id_response.ok:
            id_payload = id_response.json()
            if "error" not in id_payload:
                break
        if attempt < 2:
            time.sleep(0.75 * (attempt + 1))
    id_response.raise_for_status()
    if "error" in id_payload:
        raise RuntimeError(f"ArcGIS ID query error for {layer_url}: {id_payload['error']}")
    object_ids = sorted(int(value) for value in (id_payload.get("objectIds") or []))
    rows: list[dict[str, Any]] = []
    for offset in range(0, len(object_ids), page_size):
        batch = object_ids[offset : offset + page_size]
        params = {
            "f": "json",
            "objectIds": ",".join(str(value) for value in batch),
            "outFields": out_fields,
            "returnGeometry": str(return_geometry).lower(),
            "outSR": 4326,
        }
        payload: dict[str, Any] = {}
        for attempt in range(3):
            response = session.post(
                f"{layer_url}/query",
                data=params,
                headers={"User-Agent": USER_AGENT},
                timeout=ARCGIS_TIMEOUT_SECONDS,
            )
            if response.ok:
                payload = response.json()
                if "error" not in payload:
                    break
            if attempt < 2:
                time.sleep(0.75 * (attempt + 1))
        response.raise_for_status()
        if "error" in payload:
            raise RuntimeError(f"ArcGIS query error for {layer_url}: {payload['error']}")
        page = payload.get("features")
        if not isinstance(page, list):
            raise RuntimeError(f"ArcGIS query omitted features for {layer_url}")
        rows.extend(page)
    if len(rows) != len(object_ids):
        raise RuntimeError(
            f"ArcGIS row-count mismatch for {layer_url}: {len(rows)}/{len(object_ids)}"
        )
    return rows, metadata


def point(feature: dict[str, Any]) -> tuple[float | None, float | None]:
    geometry = feature.get("geometry") or {}
    if geometry.get("y") is not None and geometry.get("x") is not None:
        return float(geometry["y"]), float(geometry["x"])
    return None, None


def parse_mississauga_permit(feature: dict[str, Any], fetched_at: str) -> dict[str, Any]:
    attrs = feature["attributes"]
    lat, lon = point(feature)
    status = text(attrs.get("STATUS"))
    return {
        "municipal_id": f"mississauga-permit-{attrs['OBJECTID']}",
        "municipality": "Mississauga",
        "record_type": "building_permit",
        "business_name": "",
        "address": text(attrs.get("ADDRESS")),
        "postal_code": text(attrs.get("POSTAL_CODE")).upper(),
        "status": status,
        "event_date": epoch_date(attrs.get("ISSUE_DATE")),
        "expiry_date": "",
        "description": text(
            " | ".join(
                value
                for value in (
                    text(attrs.get("DESCRIPTION")),
                    text(attrs.get("SCOPE")),
                    text(attrs.get("BLDG_TYPE")),
                    text(attrs.get("APP_DETAIL")),
                )
                if value
            )
        ),
        "lat": lat,
        "lon": lon,
        "source_dataset": "City of Mississauga Building Permits",
        "source_url": f"{MISSISSAUGA_PERMITS}/{attrs['OBJECTID']}",
        "source_terms_url": MISSISSAUGA_TERMS,
        "source_modified_at": "",
        "fetched_at": fetched_at,
        "source_reliability": 0.93,
        # Permit workflow status is never evidence that a business closed.
        "is_closed_signal": "false",
    }


def parse_brampton_permit(feature: dict[str, Any], fetched_at: str) -> dict[str, Any]:
    attrs = feature["attributes"]
    lat, lon = point(feature)
    status = text(attrs.get("STATUSDESC"))
    return {
        "municipal_id": f"brampton-permit-{attrs['OBJECTID']}",
        "municipality": "Brampton",
        "record_type": "building_permit",
        "business_name": "",
        "address": text(attrs.get("ADDRESS")),
        "postal_code": "",
        "status": status,
        "event_date": epoch_date(attrs.get("ISSUEDATE")),
        "expiry_date": epoch_date(attrs.get("EXPIRYDATE")),
        "description": text(
            " | ".join(
                value
                for value in (
                    text(attrs.get("SUBDESC")),
                    text(attrs.get("WORKDESC")),
                )
                if value
            )
        ),
        "lat": lat,
        "lon": lon,
        "source_dataset": "City of Brampton Building Permits",
        "source_url": BRAMPTON_PERMITS_PAGE,
        "source_terms_url": BRAMPTON_POLICY,
        "source_modified_at": "",
        "fetched_at": fetched_at,
        "source_reliability": 0.93,
        # Permit workflow status is never evidence that a business closed.
        "is_closed_signal": "false",
    }


def parse_mississauga_licence(feature: dict[str, Any], fetched_at: str) -> dict[str, Any]:
    attrs = feature["attributes"]
    street = " ".join(
        part
        for part in (
            text(attrs.get("STREETNUMBER")),
            text(attrs.get("STREET")),
            text(attrs.get("STREETTYPE")),
            text(attrs.get("STREETDIR")),
        )
        if part
    )
    unit = " ".join(part for part in (text(attrs.get("UNITTYPE")), text(attrs.get("UNITY"))) if part)
    address = ", ".join(part for part in (street, unit, text(attrs.get("CITY"))) if part)
    return {
        "municipal_id": f"mississauga-licence-{attrs['ObjectId']}",
        "municipality": "Mississauga",
        "record_type": "business_licence",
        "business_name": text(attrs.get("BUSINESSNAME")),
        "address": address,
        "postal_code": text(attrs.get("POSTAL")).upper(),
        "status": "published licence record",
        "event_date": text(attrs.get("ISSUEDATE")),
        "expiry_date": text(attrs.get("EXIRYDATE")),
        "description": text(attrs.get("BUSINESSTYPE")),
        "lat": None,
        "lon": None,
        "source_dataset": "City of Mississauga Licensed Eateries",
        "source_url": f"{MISSISSAUGA_LICENCES}/{attrs['ObjectId']}",
        "source_terms_url": MISSISSAUGA_TERMS,
        "source_modified_at": "2019-08-27",
        "fetched_at": fetched_at,
        "source_reliability": 0.72,
        "is_closed_signal": "false",
    }


def road_midpoint(feature: dict[str, Any]) -> tuple[float | None, float | None]:
    paths = (feature.get("geometry") or {}).get("paths") or []
    points = [pair for path in paths for pair in path if len(pair) >= 2]
    if not points:
        return None, None
    pair = points[len(points) // 2]
    return float(pair[1]), float(pair[0])


def web_mercator_to_wgs84(x: Any, y: Any) -> tuple[float | None, float | None]:
    try:
        x_value, y_value = float(x), float(y)
    except (TypeError, ValueError):
        return None, None
    lon = math.degrees(x_value / 6378137.0)
    lat = math.degrees(math.atan(math.sinh(y_value / 6378137.0)))
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None, None
    return lat, lon


def brampton_csv_records(
    session: requests.Session, since: str, fetched_at: str
) -> tuple[list[dict[str, Any]], str]:
    response = session.get(
        BRAMPTON_PERMITS_CSV,
        headers={"User-Agent": USER_AGENT},
        timeout=180,
    )
    response.raise_for_status()
    frame = pd.read_csv(io.BytesIO(response.content), low_memory=False)
    required = {"X", "Y", "OBJECTID", "ADDRESS", "ISSUEDATE", "STATUSDESC"}
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise RuntimeError(f"Brampton cached CSV missing columns: {missing}")
    issued = pd.to_datetime(frame["ISSUEDATE"], utc=True, errors="coerce")
    frame = frame[issued >= pd.Timestamp(since, tz="UTC")].copy()
    rows: list[dict[str, Any]] = []
    for record in frame.to_dict(orient="records"):
        lat, lon = web_mercator_to_wgs84(record.get("X"), record.get("Y"))
        feature = {"attributes": record, "geometry": {"x": lon, "y": lat}}
        rows.append(parse_brampton_permit(feature, fetched_at))
    if not rows:
        raise RuntimeError("Brampton cached CSV had no records on or after the requested date")
    return rows, text(response.headers.get("Last-Modified"))


def fetch(output_dir: Path, since: str) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    fetched_at = utc_now()
    date_stamp = datetime.now(timezone.utc).date().isoformat()
    session = requests.Session()
    attempts: list[dict[str, Any]] = []
    municipal: list[dict[str, Any]] = []
    receipt_path = output_dir / f"municipal_receipt_{date_stamp}.json"

    tasks: list[tuple[str, str, str, Callable[[dict[str, Any], str], dict[str, Any]], bool]] = [
        (
            "Mississauga building permits",
            MISSISSAUGA_PERMITS,
            f"ISSUE_DATE >= DATE '{since}'",
            parse_mississauga_permit,
            True,
        ),
        (
            "Mississauga licensed eateries",
            MISSISSAUGA_LICENCES,
            "1=1",
            parse_mississauga_licence,
            False,
        ),
    ]
    for label, url, where, parser, geometry in tasks:
        started = utc_now()
        try:
            features, metadata = arcgis_features(
                session, url, where=where, return_geometry=geometry
            )
            parsed = [parser(feature, fetched_at) for feature in features]
            municipal.extend(parsed)
            modified = metadata.get("editingInfo", {}).get("lastEditDate")
            modified_at = epoch_date(modified)
            if modified_at:
                for row in parsed:
                    row["source_modified_at"] = row["source_modified_at"] or modified_at
            attempts.append(
                {
                    "source": label,
                    "url": url,
                    "started_at": started,
                    "status": "accepted",
                    "rows": len(parsed),
                    "where": where,
                    "source_modified_at": modified_at,
                }
            )
        except Exception as exc:
            attempts.append(
                {
                    "source": label,
                    "url": url,
                    "started_at": started,
                    "status": "failed",
                    "rows": 0,
                    "where": where,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    brampton_started = utc_now()
    try:
        brampton_rows, last_modified = brampton_csv_records(session, since, fetched_at)
        municipal.extend(brampton_rows)
        attempts.append(
            {
                "source": "Brampton building permits — GeoHub cached CSV mirror",
                "url": BRAMPTON_PERMITS_CSV,
                "started_at": brampton_started,
                "status": "accepted",
                "rows": len(brampton_rows),
                "where": f"ISSUEDATE >= {since} applied locally after official download",
                "source_modified_at": last_modified,
            }
        )
    except Exception as exc:
        attempts.append(
            {
                "source": "Brampton building permits — GeoHub cached CSV mirror",
                "url": BRAMPTON_PERMITS_CSV,
                "started_at": brampton_started,
                "status": "failed",
                "rows": 0,
                "where": f"ISSUEDATE >= {since}",
                "error": f"{type(exc).__name__}: {exc}",
            }
        )

    municipal_frame = pd.DataFrame(municipal, columns=MUNICIPAL_COLUMNS)
    failed_attempt_receipt = {
        "fetched_at": fetched_at,
        "since": since,
        "status": "failed_validation",
        "attempts": attempts,
    }
    receipt_path.write_text(
        json.dumps(failed_attempt_receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if municipal_frame.empty:
        raise RuntimeError("all municipal source attempts failed; no fallback data was created")
    if municipal_frame["municipal_id"].duplicated().any():
        raise RuntimeError("municipal sources produced duplicate municipal_id values")
    if set(municipal_frame["municipality"]) != {"Mississauga", "Brampton"}:
        raise RuntimeError("accepted municipal records do not cover both municipalities")
    if not {"building_permit", "business_licence"}.issubset(set(municipal_frame["record_type"])):
        raise RuntimeError("accepted municipal records do not include both permits and licences")
    municipal_path = output_dir / f"municipal_{date_stamp}.csv"
    municipal_frame.sort_values(["municipality", "record_type", "municipal_id"]).to_csv(
        municipal_path, index=False, lineterminator="\n"
    )

    road_rows: list[dict[str, Any]] = []
    road_where = "TYPE IN ('HWY','MJRCLS','MJRCOL','MNRCLS','MNRCOL','RAMP')"
    road_started = utc_now()
    try:
        features, metadata = arcgis_features(
            session,
            MISSISSAUGA_ROADS,
            where=road_where,
            out_fields="FID,FULLNAME,TYPE,UPDDT_GIS",
            return_geometry=True,
        )
        for feature in features:
            attrs = feature["attributes"]
            lat, lon = road_midpoint(feature)
            if lat is None or lon is None:
                continue
            road_rows.append(
                {
                    "name": text(attrs.get("FULLNAME")),
                    "highway_type": text(attrs.get("TYPE")),
                    "lat": lat,
                    "lon": lon,
                    "municipality": "Mississauga",
                    "municipal_road_id": f"mississauga-road-{attrs['FID']}",
                    "source_url": f"{MISSISSAUGA_ROADS}/{attrs['FID']}",
                    "source_terms_url": MISSISSAUGA_TERMS,
                    "source_updated_at": epoch_date(attrs.get("UPDDT_GIS")),
                    "fetched_at": fetched_at,
                }
            )
        attempts.append(
            {
                "source": "Mississauga street centrelines",
                "url": MISSISSAUGA_ROADS,
                "started_at": road_started,
                "status": "accepted" if road_rows else "rejected",
                "rows": len(road_rows),
                "where": road_where,
                "source_modified_at": epoch_date(
                    metadata.get("editingInfo", {}).get("lastEditDate")
                ),
            }
        )
    except Exception as exc:
        attempts.append(
            {
                "source": "Mississauga street centrelines",
                "url": MISSISSAUGA_ROADS,
                "started_at": road_started,
                "status": "failed",
                "rows": 0,
                "where": road_where,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )
    if not road_rows:
        raise RuntimeError("Mississauga road retry returned no usable rows; see the receipt")
    roads_path = output_dir / f"roads_mississauga_{date_stamp}.csv"
    pd.DataFrame(road_rows).sort_values("municipal_road_id").to_csv(
        roads_path, index=False, lineterminator="\n"
    )

    receipt = {
        "fetched_at": fetched_at,
        "since": since,
        "attempts": attempts,
        "municipal_path": str(municipal_path),
        "municipal_sha256": sha256(municipal_path),
        "municipal_rows": int(len(municipal_frame)),
        "municipal_rows_by_source": {
            str(key): int(value)
            for key, value in municipal_frame["source_dataset"].value_counts().sort_index().items()
        },
        "road_path": str(roads_path),
        "road_sha256": sha256(roads_path),
        "road_rows": len(road_rows),
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    parser.add_argument("--since", default="2025-01-01")
    args = parser.parse_args()
    try:
        receipt = fetch(args.output_dir, args.since)
    except Exception as exc:
        print(f"V3 FETCH FAILED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
