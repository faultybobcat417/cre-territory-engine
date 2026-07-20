#!/usr/bin/env python3
"""Fetch and verify a real, redistributable OSM commercial-location snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from network_resilience import ResilientHTTPClient


MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
DEFAULT_MUNICIPALITIES = ["Mississauga", "Brampton"]
MUNICIPALITY_WIKIDATA = {
    "Mississauga": "Q50816",
    "Brampton": "Q44198",
    "Toronto": "Q172",
    "Hamilton": "Q133116",
    "Vaughan": "Q44013",
    "Markham": "Q44016",
    "Oakville": "Q424984",
    "Burlington": "Q34218",
    "Kitchener": "Q200166",
    "Waterloo": "Q639408",
    "Guelph": "Q504114",
    "London": "Q92561",
    "Ajax": "Q386567",
    "Pickering": "Q386626",
    "Whitby": "Q386338",
    "Oshawa": "Q211867",
    "Niagara Falls": "Q274120",
    "Barrie": "Q34183",
    "Peterborough": "Q776930",
}
SOUTHERN_ONTARIO_BOUNDS = (42.5, 44.5, -81.5, -78.5)
MIN_ROWS = 500
USER_AGENT = "CRE-Territory-Engine/1.0 (educational prototype; OSM snapshot builder)"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def query_for(municipality: str) -> str:
    wikidata_filter = f'["wikidata"="{MUNICIPALITY_WIKIDATA[municipality]}"]' if municipality in MUNICIPALITY_WIKIDATA else ""
    return f"""
[out:json][timeout:120];
area["name"="{municipality}"]["boundary"="administrative"]{wikidata_filter}->.a;
(
  nwr["name"]["shop"](area.a);
  nwr["name"]["office"](area.a);
  nwr["name"]["industrial"](area.a);
  nwr["name"]["building"="warehouse"](area.a);
  nwr["name"]["amenity"~"^(restaurant|cafe|fast_food|dentist|clinic|hospital)$"](area.a);
  nwr["name"]["craft"](area.a);
  nwr["name"]["disused:shop"](area.a);
  nwr["name"]["abandoned:shop"](area.a);
  nwr["name"]["shop"="vacant"](area.a);
);
out center tags meta qt;
""".strip()


def road_query_for(municipality: str) -> str:
    wikidata_filter = f'["wikidata"="{MUNICIPALITY_WIKIDATA[municipality]}"]' if municipality in MUNICIPALITY_WIKIDATA else ""
    return f"""
[out:json][timeout:120];
area["name"="{municipality}"]["boundary"="administrative"]{wikidata_filter}->.a;
way["name"]["highway"~"^(motorway|trunk|primary|secondary)$"](area.a);
out center tags qt;
""".strip()


def post_overpass(
    url: str,
    query: str,
    timeout: int = 180,
    *,
    client: ResilientHTTPClient,
) -> dict[str, Any]:
    response = client.request(
        "POST",
        url,
        data={"data": query},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload.get("elements"), list):
        raise ValueError("Overpass response omitted an elements list")
    return payload


def point_for(element: dict[str, Any]) -> tuple[float | None, float | None]:
    lat = element.get("lat")
    lon = element.get("lon")
    if lat is None or lon is None:
        center = element.get("center", {})
        lat, lon = center.get("lat"), center.get("lon")
    return lat, lon


def clean_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def classify(tags: dict[str, Any]) -> tuple[str, str]:
    amenity = clean_text(tags.get("amenity")).lower()
    shop = clean_text(
        tags.get("shop") or tags.get("disused:shop") or tags.get("abandoned:shop")
    ).lower()
    office = clean_text(tags.get("office")).lower()
    industrial = clean_text(tags.get("industrial")).lower()
    building = clean_text(tags.get("building")).lower()
    craft = clean_text(tags.get("craft")).lower()
    if industrial or building == "warehouse":
        return "industrial/warehouse", f"industrial={industrial or '-'}; building={building or '-'}"
    if amenity in {"restaurant", "cafe", "fast_food"}:
        return "food_service", f"amenity={amenity}"
    if amenity in {"dentist", "clinic", "hospital"}:
        return "medical", f"amenity={amenity}"
    if shop:
        return "retail", f"shop={shop}"
    if office:
        return "office", f"office={office}"
    if craft:
        return "services", f"craft={craft}"
    return "other_commercial", "commercial tag present"


def make_address(tags: dict[str, Any], municipality: str) -> dict[str, str]:
    unit = clean_text(tags.get("addr:unit"))
    number = clean_text(tags.get("addr:housenumber"))
    street = clean_text(tags.get("addr:street") or tags.get("addr:place"))
    city = clean_text(tags.get("addr:city")) or municipality
    province = clean_text(tags.get("addr:province")) or "ON"
    postcode = clean_text(tags.get("addr:postcode")).upper()
    street_line = " ".join(part for part in [number, street] if part)
    if unit and street_line:
        street_line = f"Unit {unit}, {street_line}"
    full = ", ".join(part for part in [street_line, city, province, postcode] if part)
    if number and street and postcode:
        quality = "complete_with_postcode"
    elif number and street:
        quality = "complete_street_address"
    elif street:
        quality = "partial"
    else:
        quality = "missing"
    return {
        "address_unit": unit,
        "address_number": number,
        "address_street": street,
        "address_city": city,
        "address_province": province,
        "address_postcode": postcode,
        "full_address": full,
        "address_quality": quality,
    }


def parse_elements(payload: dict[str, Any], municipality: str, fetched_at: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for element in payload["elements"]:
        tags = element.get("tags", {})
        name = clean_text(tags.get("name"))
        lat, lon = point_for(element)
        if not name or lat is None or lon is None:
            continue
        category, primary_tag = classify(tags)
        osm_type = clean_text(element.get("type"))
        numeric_id = int(element["id"])
        osm_id = f"{osm_type}/{numeric_id}"
        shop = clean_text(tags.get("shop")).lower()
        amenity = clean_text(tags.get("amenity")).lower()
        closed_tags = {
            key: clean_text(tags.get(key))
            for key in ("disused", "abandoned", "vacant", "disused:shop", "abandoned:shop")
            if clean_text(tags.get(key))
        }
        operational_status = "possibly_closed" if (
            shop == "vacant"
            or any(str(value).casefold() not in {"", "no", "false", "0"} for value in closed_tags.values())
        ) else "operating_unverified"
        address = make_address(tags, municipality)
        rows.append(
            {
                "name": name,
                "category": category,
                "lat": float(lat),
                "lon": float(lon),
                **address,
                "municipality": municipality,
                "osm_type": osm_type,
                "osm_numeric_id": numeric_id,
                "osm_id": osm_id,
                "source": "OSM",
                "source_url": f"https://www.openstreetmap.org/{osm_type}/{numeric_id}",
                "fetched_at": fetched_at,
                "source_timestamp": clean_text(element.get("timestamp")),
                "source_reliability": 0.78,
                "raw_primary_tag": primary_tag,
                "website": clean_text(tags.get("contact:website") or tags.get("website")),
                "phone": clean_text(tags.get("contact:phone") or tags.get("phone")),
                "email": clean_text(tags.get("contact:email") or tags.get("email")),
                "opening_hours": clean_text(tags.get("opening_hours")),
                "brand": clean_text(tags.get("brand")),
                "operational_status": operational_status,
                "closed_evidence": json.dumps(closed_tags, sort_keys=True) if closed_tags else "",
                "is_anchor": shop in {"mall", "supermarket", "department_store", "wholesale"}
                or amenity == "hospital",
            }
        )
    return rows


def parse_roads(payload: dict[str, Any], municipality: str, fetched_at: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for element in payload["elements"]:
        tags = element.get("tags", {})
        lat, lon = point_for(element)
        if lat is None or lon is None:
            continue
        numeric_id = int(element["id"])
        rows.append(
            {
                "name": clean_text(tags.get("name")),
                "highway_type": clean_text(tags.get("highway")),
                "lat": float(lat),
                "lon": float(lon),
                "municipality": municipality,
                "osm_id": f"way/{numeric_id}",
                "source_url": f"https://www.openstreetmap.org/way/{numeric_id}",
                "fetched_at": fetched_at,
            }
        )
    return rows


def validate_snapshot(frame: pd.DataFrame) -> dict[str, Any]:
    required = {"name", "category", "lat", "lon", "municipality", "osm_id", "source_url"}
    missing_columns = sorted(required.difference(frame.columns))
    if missing_columns:
        raise AssertionError(f"snapshot missing columns: {missing_columns}")
    if len(frame) < MIN_ROWS:
        raise AssertionError(f"only {len(frame)} usable rows; minimum is {MIN_ROWS}")
    if frame["name"].isna().any() or frame["name"].astype(str).str.strip().eq("").any():
        raise AssertionError("null/blank names detected")
    if frame["osm_id"].duplicated().any():
        dupes = frame.loc[frame["osm_id"].duplicated(), "osm_id"].head().tolist()
        raise AssertionError(f"duplicate osm_ids detected: {dupes}")
    min_lat, max_lat, min_lon, max_lon = SOUTHERN_ONTARIO_BOUNDS
    in_bounds = frame["lat"].between(min_lat, max_lat) & frame["lon"].between(min_lon, max_lon)
    if not bool(in_bounds.all()):
        raise AssertionError(f"{int((~in_bounds).sum())} coordinates outside Southern Ontario bounds")
    complete = frame["address_quality"].isin({"complete_with_postcode", "complete_street_address"})
    return {
        "rows": int(len(frame)),
        "municipalities": {k: int(v) for k, v in frame["municipality"].value_counts().sort_index().items()},
        "categories": {k: int(v) for k, v in frame["category"].value_counts().sort_index().items()},
        "complete_address_pct": round(float(complete.mean() * 100), 2),
        "complete_address_rows": int(complete.sum()),
        "duplicate_osm_ids": int(frame["osm_id"].duplicated().sum()),
        "null_names": int(frame["name"].isna().sum()),
        "bounds": SOUTHERN_ONTARIO_BOUNDS,
    }


def optional_catalog_checks(client: ResilientHTTPClient) -> list[str]:
    sources = {
        "Mississauga ArcGIS open-data catalog": "https://data.mississauga.ca/api/feed/dcat-us/1.1.json",
        "Brampton ArcGIS open-data catalog": "https://geohub.brampton.ca/api/feed/dcat-us/1.1.json",
    }
    lines: list[str] = []
    for label, url in sources.items():
        try:
            response = client.request(
                "GET", url, timeout=30, headers={"User-Agent": USER_AGENT}
            )
            keywords = Counter()
            if response.ok:
                lowered = response.text.lower()
                for keyword in ("business licence", "business license", "building permit", "vacancy"):
                    keywords[keyword] = lowered.count(keyword)
            lines.append(
                f"- {utc_now()} | OPTIONAL | {label} | HTTP {response.status_code} | "
                f"keyword counts {dict(keywords)} | Not ingested: no stable, directly suitable location-level feed was established."
            )
        except Exception as exc:  # network/source failure is intentionally non-blocking
            lines.append(f"- {utc_now()} | OPTIONAL | {label} | FAILED {type(exc).__name__}: {exc} | Not ingested.")
    return lines


def fetch(
    municipalities: list[str],
    output_dir: Path,
    network_settings: dict[str, Any],
) -> tuple[Path, dict[str, Any]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    client = ResilientHTTPClient(network_settings)
    fetched_at = utc_now()
    log_path = output_dir / "source_log.md"
    if log_path.exists():
        source_log = [log_path.read_text(encoding="utf-8").rstrip(), "", f"## Fetch run {fetched_at}", ""]
    else:
        source_log = [
            "# Source Attempt Log",
            "",
            "This file records live-source attempts. Optional-source failures do not affect the offline demo.",
            "",
            f"## Fetch run {fetched_at}",
            "",
        ]
    accepted: pd.DataFrame | None = None
    accepted_url = ""
    accepted_road_rows: list[dict[str, Any]] = []

    for mirror in MIRRORS:
        all_rows: list[dict[str, Any]] = []
        mirror_failed = False
        for municipality in municipalities:
            try:
                payload = post_overpass(
                    mirror, query_for(municipality), client=client
                )
                parsed = parse_elements(payload, municipality, fetched_at)
                all_rows.extend(parsed)
                source_log.append(
                    f"- {utc_now()} | PRIMARY | {mirror} | {municipality} | SUCCESS | {len(parsed)} parsed locations"
                )
            except Exception as exc:
                mirror_failed = True
                source_log.append(
                    f"- {utc_now()} | PRIMARY | {mirror} | {municipality} | FAILED {type(exc).__name__}: {exc}"
                )
                break
        if mirror_failed:
            continue
        frame = pd.DataFrame(all_rows)
        if not frame.empty:
            frame = frame.drop_duplicates(subset=["osm_id"], keep="first").sort_values("osm_id").reset_index(drop=True)
        if len(frame) < MIN_ROWS:
            source_log.append(
                f"- {utc_now()} | PRIMARY | {mirror} | REJECTED | {len(frame)} rows is below {MIN_ROWS}; trying next mirror"
            )
            continue
        missing_municipalities = sorted(set(municipalities).difference(frame["municipality"].unique()))
        if missing_municipalities:
            source_log.append(
                f"- {utc_now()} | PRIMARY | {mirror} | REJECTED | no usable rows for {missing_municipalities}"
            )
            continue
        try:
            validate_snapshot(frame)
        except AssertionError as exc:
            source_log.append(f"- {utc_now()} | PRIMARY | {mirror} | REJECTED | {exc}")
            continue
        accepted = frame
        accepted_url = mirror
        source_log.append(f"- {utc_now()} | PRIMARY | {mirror} | ACCEPTED | {len(frame)} verified rows")
        for municipality in municipalities:
            for road_mirror in MIRRORS:
                try:
                    road_payload = post_overpass(
                        road_mirror,
                        road_query_for(municipality),
                        timeout=90,
                        client=client,
                    )
                    road_rows = parse_roads(road_payload, municipality, fetched_at)
                    source_log.append(
                        f"- {utc_now()} | SUPPORTING | {road_mirror} | {municipality} roads | SUCCESS | {len(road_rows)} rows"
                    )
                    if road_rows:
                        accepted_road_rows.extend(road_rows)
                        break
                except Exception as exc:
                    source_log.append(
                        f"- {utc_now()} | SUPPORTING | {road_mirror} | {municipality} roads | FAILED {type(exc).__name__}: {exc}"
                    )
        break

    source_log.extend(optional_catalog_checks(client))
    log_path.write_text("\n".join(source_log) + "\n", encoding="utf-8")
    if accepted is None:
        raise RuntimeError(
            "All real OSM source attempts failed or returned fewer than 500 verified rows. "
            "No synthetic fallback was created; see data/source_log.md."
        )

    date_stamp = datetime.now(timezone.utc).date().isoformat()
    snapshot_path = output_dir / f"snapshot_{date_stamp}.csv"
    accepted.to_csv(snapshot_path, index=False, lineterminator="\n")
    demo_path = output_dir / "snapshot_demo.csv"
    shutil.copyfile(snapshot_path, demo_path)

    roads = pd.DataFrame(accepted_road_rows)
    if not roads.empty:
        roads = roads.drop_duplicates(subset=["osm_id"]).sort_values("osm_id").reset_index(drop=True)
    roads.to_csv(output_dir / "roads_demo.csv", index=False, lineterminator="\n")

    receipt = validate_snapshot(accepted)
    receipt.update(
        {
            "accepted_mirror": accepted_url,
            "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
            "snapshot_path": str(snapshot_path),
            "demo_path": str(demo_path),
            "road_rows": int(len(roads)),
            "fetched_at": fetched_at,
            "network_receipts": client.receipts,
        }
    )
    (output_dir / "snapshot_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return snapshot_path, receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--municipality", action="append", dest="municipalities")
    parser.add_argument("--output-dir", type=Path, default=Path("data"))
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    municipalities = args.municipalities or DEFAULT_MUNICIPALITIES
    try:
        from engine import load_config

        path, receipt = fetch(
            municipalities, args.output_dir, load_config(args.config)["network"]
        )
    except Exception as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1
    print(f"VERIFIED SNAPSHOT: {path}")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
