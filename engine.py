"""Core deterministic scoring, territory, routing, and output logic."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import folium
import numpy as np
import pandas as pd
import yaml
from branca.element import Element
from sklearn.cluster import KMeans
from sklearn.neighbors import BallTree

from config_protocol import load_yaml_unique


EARTH_RADIUS_KM = 6371.0088
ENGINE_LABELS = {
    "buyer": "Buyer",
    "seller": "Seller",
    "investor": "Investor",
    "leasing_landlord": "Leasing — Landlord",
    "leasing_tenant": "Leasing — Tenant",
}
SIGNAL_COLUMNS = {
    "density": "local_density_score",
    "corridor_access": "corridor_access_score",
    "property_mix_imbalance": "property_mix_imbalance",
    "anchor_proximity": "anchor_proximity_score",
    "low_competitive_saturation": "low_competitive_saturation",
    "recent_edit_proxy": "recent_edit_proxy",
}
SIGNAL_LABELS = {
    "need_prior": "category CRE-need prior",
    "density": "nearby commercial density",
    "corridor_access": "major-road proximity",
    "property_mix_imbalance": "local property-mix imbalance",
    "anchor_proximity": "anchor proximity",
    "low_competitive_saturation": "low same-category saturation",
    "recent_edit_proxy": "recent OSM edit proxy",
    "municipal_permit": "nearby municipal permit activity",
    "market_change": "permit-stream market change",
}
OUTPUT_COLUMNS = [
    "name",
    "full address",
    "municipality",
    "category",
    "most-likely opportunity type",
    "priority score",
    "confidence",
    "reasons",
    "signals/evidence",
    "data-source references",
    "recommended timing",
    "conversation angle",
    "field instruction",
    "uncertainty/warning",
    "route position",
]
FEEDBACK_COLUMNS = [
    "recorded_at",
    "run_date",
    "representative",
    "osm_id",
    "business_name",
    "category",
    "recommended_engine",
    "visited",
    "decision_maker_reached",
    "conversation_completed",
    "interest_level",
    "opportunity_type_discovered",
    "follow_up_required",
    "appointment_booked",
    "lead_created",
    "incorrect_recommendation",
    "outcome",
    "follow_up_due",
    "lease_expiry_date",
    "checkin_lat",
    "checkin_lon",
    "checkin_at",
    "failure_reason",
    "notes",
    "manager_review",
    "quarantined",
    "anomaly_reason",
    "evidence_status",
]
CONFIG_ROOT_KEYS = {
    "asset_classes", "category_priors", "confidence_bands", "confidence_weights",
    "date", "day_planning", "engine_eligibility", "engine_family_weights",
    "engine_signal_weights", "excluded_businesses", "excluded_industries",
    "excluded_operational_status", "excluded_osm_ids", "feedback_learning",
    "feedback_path", "flywheel", "freshness", "geography", "location_notes_path",
    "market_change", "max_travel_radius_km", "minimum_confidence", "municipal_path",
    "municipalities", "network", "number_of_recommendations", "opportunity_types",
    "previous_snapshot_path", "previously_visited", "representative", "reps_path",
    "require_complete_street_address", "risk_adjusted_ranking", "roads_path",
    "roads_paths", "run_time_local", "sales_playbook", "scoring_families",
    "scoring_guardrails", "scoring_weights", "seed", "selection_constraints",
    "signal_engineering", "snapshot_path", "start_location", "transit_stops_path",
    "update_log_path", "v5_signals", "vacancy_context_path", "validation_simulation",
}


class EngineError(RuntimeError):
    """Raised for operator-actionable configuration or data failures."""


PERSON_NAME_PATTERNS = [
    re.compile(r"\b(?:mr|mrs|ms|miss|dr)\.?\s+", re.I),
    re.compile(r"\b[A-Z][A-Z'-]+,\s*[A-Z][a-z'-]+\b"),
    re.compile(r"\b(?:law office of|dentistry of|clinic of)\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b", re.I),
]


def appears_personal_name(value: Any) -> bool:
    """Conservative output guard for explicit individual-name forms."""
    return any(pattern.search(str(value or "")) for pattern in PERSON_NAME_PATTERNS)


@dataclass
class RunResult:
    recommendations: pd.DataFrame
    internal_recommendations: pd.DataFrame
    manifest: dict[str, Any]
    output_dir: Path


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    try:
        config = load_yaml_unique(path)
    except (OSError, yaml.YAMLError) as exc:
        raise EngineError(f"could not load config {path}: {exc}") from exc
    if not isinstance(config, dict):
        raise EngineError("config file must contain a YAML mapping")
    extends = config.pop("extends", None)
    if extends:
        base_path = (path.parent / str(extends)).resolve()
        base = load_config(base_path)

        def merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
            result = dict(left)
            for key, value in right.items():
                if isinstance(value, dict) and isinstance(result.get(key), dict):
                    result[key] = merge(result[key], value)
                else:
                    result[key] = value
            return result

        config = merge(base, config)
    unknown = sorted(set(config).difference(CONFIG_ROOT_KEYS))
    if unknown:
        raise EngineError(f"unknown top-level config keys: {unknown}")
    required = {
        "date",
        "representative",
        "snapshot_path",
        "start_location",
        "municipalities",
        "network",
        "max_travel_radius_km",
        "number_of_recommendations",
        "engine_signal_weights",
        "engine_family_weights",
        "scoring_families",
        "scoring_weights",
        "scoring_guardrails",
        "engine_eligibility",
        "signal_engineering",
        "selection_constraints",
        "day_planning",
        "category_priors",
        "seed",
    }
    missing = sorted(required.difference(config))
    if missing:
        raise EngineError(f"config is missing required keys: {missing}")
    if int(config["number_of_recommendations"]) != 10:
        raise EngineError("this assignment build requires number_of_recommendations: 10")
    network = config["network"]
    if set(network) != {
        "maximum_attempts",
        "base_delay_seconds",
        "maximum_delay_seconds",
        "retry_status_codes",
        "circuit_breaker",
    }:
        raise EngineError("network must define retry, backoff, status, and circuit-breaker controls")
    if int(network["maximum_attempts"]) < 1:
        raise EngineError("network.maximum_attempts must be positive")
    engines = set(ENGINE_LABELS)
    if set(config["engine_signal_weights"]) != engines:
        raise EngineError(f"engine_signal_weights must define exactly {sorted(engines)}")
    for engine, weights in config["engine_signal_weights"].items():
        if abs(sum(float(v) for v in weights.values()) - 1.0) > 1e-8:
            raise EngineError(f"signal weights for {engine} must sum to 1.0")
    if set(config["engine_family_weights"]) != engines:
        raise EngineError(f"engine_family_weights must define exactly {sorted(engines)}")
    expected_families = {"fit", "intent", "reachability", "timing", "mandate_value", "cost"}
    if set(config["scoring_families"]) != expected_families:
        raise EngineError(f"scoring_families must define exactly {sorted(expected_families)}")
    for family, weights in config["scoring_families"].items():
        if abs(sum(float(v) for v in weights.values()) - 1.0) > 1e-8:
            raise EngineError(f"signal weights for scoring family {family} must sum to 1.0")
    for engine, weights in config["engine_family_weights"].items():
        if set(weights) != expected_families:
            raise EngineError(f"family weights for {engine} must define {sorted(expected_families)}")
        positive = sum(float(value) for family, value in weights.items() if family != "cost")
        if abs(positive - 1.0) > 1e-8:
            raise EngineError(f"positive family weights for {engine} must sum to 1.0")
    maximum_mandate = float(config["scoring_guardrails"].get("max_mandate_value_weight", -1))
    if not 0.0 < maximum_mandate <= 1.0:
        raise EngineError("scoring_guardrails.max_mandate_value_weight must be in (0, 1]")
    excessive = sorted(
        engine
        for engine, weights in config["engine_family_weights"].items()
        if float(weights["mandate_value"]) > maximum_mandate + 1e-12
    )
    if excessive:
        raise EngineError(f"mandate_value weight exceeds the configured cap for: {excessive}")
    eligibility = config["engine_eligibility"]
    if set(eligibility) != {"chain_operator"}:
        raise EngineError("engine_eligibility must define exactly chain_operator")
    chain_controls = eligibility["chain_operator"]
    if set(chain_controls) != {"enabled", "blocked_engines", "reason_label"}:
        raise EngineError(
            "engine_eligibility.chain_operator must define enabled, blocked_engines, and reason_label"
        )
    blocked_engines = list(chain_controls["blocked_engines"])
    if not blocked_engines or len(blocked_engines) != len(set(blocked_engines)):
        raise EngineError("chain_operator.blocked_engines must be a non-empty unique list")
    if not set(blocked_engines).issubset(engines):
        raise EngineError("chain_operator.blocked_engines contains an unknown engine")
    if not str(chain_controls["reason_label"]).strip():
        raise EngineError("chain_operator.reason_label cannot be blank")
    expected_score_controls = {
        "priority_scale",
        "agreement_margin_weight",
        "agreement_signal_weight",
    }
    if set(config["scoring_weights"]) != expected_score_controls:
        raise EngineError(f"scoring_weights must define exactly {sorted(expected_score_controls)}")
    if any(int(value) < 1 for value in config["selection_constraints"].values()):
        raise EngineError("selection constraints must be positive integers")
    confidence_sum = sum(float(v) for v in config["confidence_weights"].values())
    if abs(confidence_sum - 1.0) > 1e-8:
        raise EngineError("confidence_weights must sum to 1.0")
    return config


def canonical_config_hash(config: dict[str, Any]) -> str:
    canonical = yaml.safe_dump(config, sort_keys=True, allow_unicode=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def haversine_km(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> np.ndarray:
    lat1a = np.radians(np.asarray(lat1, dtype=float))
    lon1a = np.radians(np.asarray(lon1, dtype=float))
    lat2a = np.radians(np.asarray(lat2, dtype=float))
    lon2a = np.radians(np.asarray(lon2, dtype=float))
    dlat = lat2a - lat1a
    dlon = lon2a - lon1a
    value = np.sin(dlat / 2.0) ** 2 + np.cos(lat1a) * np.cos(lat2a) * np.sin(dlon / 2.0) ** 2
    return EARTH_RADIUS_KM * 2.0 * np.arcsin(np.sqrt(np.clip(value, 0.0, 1.0)))


def _log_normalize(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    scale = float(np.percentile(values, 95)) if len(values) else 0.0
    if scale <= 0:
        return np.zeros_like(values)
    return np.clip(np.log1p(values) / math.log1p(scale), 0.0, 1.0)


def _as_bool(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes", "y"})


def normalize_address_key(value: Any, municipality: Any = "") -> str:
    raw = str(value or "").casefold()
    raw = re.sub(r"^(?:unit|suite)\b[^,]*,\s*", "", raw)
    raw = re.sub(r"^#\s*[#a-z0-9-]+\s*,?\s*", "", raw)
    raw = re.sub(r"[^a-z0-9]+", " ", raw).strip()
    replacements = {
        "rd": "road",
        "st": "street",
        "ave": "avenue",
        "blvd": "boulevard",
        "dr": "drive",
        "hwy": "highway",
        "crt": "court",
        "ct": "court",
        "pkwy": "parkway",
    }
    tokens = [replacements.get(token, token) for token in raw.split()]
    start = next((index for index, token in enumerate(tokens) if re.fullmatch(r"\d+[a-z]?", token)), None)
    if start is None:
        return ""
    stop_words = {
        "mississauga",
        "brampton",
        "ontario",
        "on",
        "canada",
        "unit",
        "suite",
    }
    street_tokens = [token for token in tokens[start : start + 6] if token not in stop_words]
    if len(street_tokens) < 2:
        return ""
    city = re.sub(r"[^a-z0-9]+", "", str(municipality or "").casefold())
    return "|".join([city, *street_tokens[:4]])


def read_feedback(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=FEEDBACK_COLUMNS)
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    for column in FEEDBACK_COLUMNS:
        if column not in frame:
            frame[column] = ""
    return frame[FEEDBACK_COLUMNS]


def feedback_prior_adjustments(config: dict[str, Any], feedback: pd.DataFrame) -> dict[tuple[str, str], dict[str, float]]:
    learning = config["feedback_learning"]
    minimum = int(learning["minimum_samples"])
    strength = float(learning["beta_prior_strength"])
    clamp = float(learning["maximum_prior_delta"])
    adjustments: dict[tuple[str, str], dict[str, float]] = {}
    if feedback.empty:
        return adjustments

    accepted_status = {str(value).upper() for value in learning["accepted_evidence_status"]}
    feedback = feedback[
        feedback["evidence_status"].astype(str).str.upper().isin(accepted_status)
        & ~_as_bool(feedback["quarantined"])
    ]
    visited = feedback[_as_bool(feedback["visited"])].copy()
    if visited.empty:
        return adjustments
    success = (
        _as_bool(visited["lead_created"])
        | _as_bool(visited["appointment_booked"])
        | _as_bool(visited["follow_up_required"])
        | visited["interest_level"].str.lower().isin({"high", "medium"})
    ) & ~_as_bool(visited["incorrect_recommendation"])
    visited["_success"] = success.astype(int)
    for (category, engine), group in visited.groupby(["category", "recommended_engine"], sort=True):
        if category not in config["category_priors"] or engine not in ENGINE_LABELS:
            continue
        n = int(len(group))
        if n < minimum:
            continue
        successes = int(group["_success"].sum())
        base = float(config["category_priors"][category][engine])
        posterior = (strength * base + successes) / (strength + n)
        adjusted = float(np.clip(posterior, base - clamp, base + clamp))
        adjustments[(category, engine)] = {
            "base": base,
            "adjusted": adjusted,
            "n": float(n),
            "successes": float(successes),
        }
    return adjustments


def add_municipal_signals(
    frame: pd.DataFrame, config: dict[str, Any], as_of: pd.Timestamp
) -> tuple[pd.DataFrame, dict[str, Any] | None]:
    path = Path(config["municipal_path"])
    defaults: dict[str, Any] = {
        "municipal_match": False,
        "municipal_match_type": "none",
        "municipal_source_url": "",
        "municipal_source_dataset": "",
        "municipal_record_id": "",
        "municipal_description": "",
        "municipal_event_date": "",
        "municipal_fetched_at": "",
        "municipal_source_modified_at": "",
        "municipal_distance_km": np.nan,
        "permit_count_recent": 0,
        "permit_count_baseline": 0,
        "permit_rate_ratio": 0.0,
        "permit_freshness_score": 0.0,
        "permit_intent_score": 0.0,
        "market_change_score": 0.0,
        "market_change_flag": False,
        "licence_match": False,
    }
    for column, value in defaults.items():
        frame[column] = value
    if not path.exists() or path.stat().st_size == 0:
        return frame, None
    municipal = pd.read_csv(path, dtype={"municipal_id": str}, low_memory=False)
    required = {
        "municipal_id",
        "municipality",
        "record_type",
        "address",
        "event_date",
        "lat",
        "lon",
        "source_dataset",
        "source_url",
        "source_reliability",
    }
    missing = sorted(required.difference(municipal.columns))
    if missing:
        raise EngineError(f"municipal source missing required columns: {missing}")
    municipal["_event_time"] = pd.to_datetime(municipal["event_date"], utc=True, errors="coerce")
    frame["_address_key"] = [
        normalize_address_key(address, municipality)
        for address, municipality in zip(frame["full_address"], frame["municipality"])
    ]
    licences = municipal[municipal["record_type"].eq("business_licence")].copy()
    licences["_address_key"] = [
        normalize_address_key(address, municipality)
        for address, municipality in zip(licences["address"], licences["municipality"])
    ]
    licences = licences[licences["_address_key"].ne("")].sort_values(
        ["_event_time", "municipal_id"], na_position="first"
    )
    licence_lookup = licences.drop_duplicates("_address_key", keep="last").set_index("_address_key")
    for index, key in frame["_address_key"].items():
        if key and key in licence_lookup.index:
            record = licence_lookup.loc[key]
            if isinstance(record, pd.DataFrame):
                record = record.iloc[-1]
            frame.at[index, "licence_match"] = True
            frame.at[index, "municipal_match"] = True
            frame.at[index, "municipal_match_type"] = "business_licence_address"
            frame.at[index, "municipal_source_url"] = str(record["source_url"])
            frame.at[index, "municipal_source_dataset"] = str(record["source_dataset"])
            frame.at[index, "municipal_record_id"] = str(record["municipal_id"])
            frame.at[index, "municipal_description"] = str(record.get("description", ""))
            frame.at[index, "municipal_event_date"] = str(record.get("event_date", ""))
            frame.at[index, "municipal_fetched_at"] = str(record.get("fetched_at", ""))
            frame.at[index, "municipal_source_modified_at"] = str(
                record.get("source_modified_at", "")
            )

    permits = municipal[municipal["record_type"].eq("building_permit")].copy()
    permits = permits[
        permits["lat"].notna()
        & permits["lon"].notna()
        & permits["_event_time"].notna()
        & permits["lat"].between(42.5, 44.5)
        & permits["lon"].between(-81.5, -78.5)
    ].reset_index(drop=True)
    if not permits.empty:
        permit_coords = np.radians(permits[["lat", "lon"]].to_numpy(dtype=float))
        permit_tree = BallTree(permit_coords, metric="haversine")
        candidate_coords = np.radians(frame[["lat", "lon"]].to_numpy(dtype=float))
        radius = float(config["geography"]["municipal_match_radius_km"]) / EARTH_RADIUS_KM
        neighbours, distances = permit_tree.query_radius(
            candidate_coords, r=radius, return_distance=True, sort_results=True
        )
        recent_days = float(config["market_change"]["recent_window_days"])
        baseline_days = float(config["market_change"]["baseline_window_days"])
        recent_start = as_of - pd.Timedelta(days=recent_days)
        baseline_start = recent_start - pd.Timedelta(days=baseline_days)
        minimum_recent = int(config["market_change"]["minimum_recent_permits"])
        ratio_threshold = float(config["market_change"]["permit_ratio_for_flag"])
        permit_half_life = float(config["freshness"]["half_life_days"]["municipal_permit"])
        for position, (indexes, distance_values) in enumerate(zip(neighbours, distances)):
            if len(indexes) == 0:
                continue
            candidate_city = str(frame.iloc[position]["municipality"])
            local = permits.iloc[indexes].copy()
            local["_distance_km"] = distance_values * EARTH_RADIUS_KM
            local = local[local["municipality"].astype(str).eq(candidate_city)]
            if local.empty:
                continue
            recent = local[(local["_event_time"] >= recent_start) & (local["_event_time"] <= as_of)]
            baseline = local[
                (local["_event_time"] >= baseline_start) & (local["_event_time"] < recent_start)
            ]
            recent_count, baseline_count = int(len(recent)), int(len(baseline))
            recent_rate = recent_count / recent_days
            baseline_rate = baseline_count / baseline_days
            ratio = recent_rate / baseline_rate if baseline_rate > 0 else (ratio_threshold if recent_count else 0.0)
            newest = local.sort_values(["_event_time", "municipal_id"], na_position="first").iloc[-1]
            newest_age = max((as_of - newest["_event_time"]).total_seconds() / 86400.0, 0.0)
            permit_freshness = math.exp(-math.log(2.0) * newest_age / permit_half_life)
            intent = min(recent_count / max(minimum_recent, 1), 1.0) * permit_freshness
            change_score = min(ratio / max(ratio_threshold, 1e-12), 1.0) if recent_count else 0.0
            index = frame.index[position]
            frame.at[index, "municipal_match"] = True
            frame.at[index, "municipal_match_type"] = (
                str(frame.at[index, "municipal_match_type"]) + "+building_permit_proximity"
                if frame.at[index, "licence_match"]
                else "building_permit_proximity"
            )
            frame.at[index, "municipal_source_url"] = str(newest["source_url"])
            frame.at[index, "municipal_source_dataset"] = str(newest["source_dataset"])
            frame.at[index, "municipal_record_id"] = str(newest["municipal_id"])
            frame.at[index, "municipal_description"] = str(newest.get("description", ""))
            frame.at[index, "municipal_event_date"] = newest["_event_time"].date().isoformat()
            frame.at[index, "municipal_fetched_at"] = str(newest.get("fetched_at", ""))
            frame.at[index, "municipal_source_modified_at"] = str(
                newest.get("source_modified_at", "")
            )
            frame.at[index, "municipal_distance_km"] = float(newest["_distance_km"])
            frame.at[index, "permit_count_recent"] = recent_count
            frame.at[index, "permit_count_baseline"] = baseline_count
            frame.at[index, "permit_rate_ratio"] = ratio
            frame.at[index, "permit_freshness_score"] = permit_freshness
            frame.at[index, "permit_intent_score"] = intent
            frame.at[index, "market_change_score"] = change_score
            frame.at[index, "market_change_flag"] = recent_count >= minimum_recent and ratio >= ratio_threshold
    match_count = int(_as_bool(frame["municipal_match"]).sum())
    licence_count = int(_as_bool(frame["licence_match"]).sum())
    receipt = {
        "path": str(path),
        "sha256": sha256_file(path),
        "rows": int(len(municipal)),
        "candidate_rows": int(len(frame)),
        "matched_candidates": match_count,
        "match_rate_pct": round(match_count / max(len(frame), 1) * 100.0, 4),
        "licence_address_matches": licence_count,
        "permit_proximity_matches": int((frame["municipal_match_type"].astype(str).str.contains("permit")).sum()),
        "match_radius_km": float(config["geography"]["municipal_match_radius_km"]),
    }
    frame = frame.drop(columns=["_address_key"])
    return frame, receipt


def load_and_engineer(
    config: dict[str, Any], feedback: pd.DataFrame | None = None
) -> tuple[pd.DataFrame, list[str]]:
    snapshot_path = Path(config["snapshot_path"])
    if not snapshot_path.exists():
        raise EngineError(f"snapshot not found: {snapshot_path}; run fetch_data.py once while online")
    frame = pd.read_csv(snapshot_path)
    required = {
        "name",
        "category",
        "lat",
        "lon",
        "full_address",
        "address_quality",
        "municipality",
        "osm_id",
        "source_url",
        "fetched_at",
        "source_timestamp",
        "source_reliability",
        "is_anchor",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise EngineError(f"snapshot missing required columns: {missing}")
    if frame["osm_id"].duplicated().any():
        raise EngineError("snapshot contains duplicate osm_id values")
    if frame["name"].isna().any():
        raise EngineError("snapshot contains null business names")
    if not (frame["lat"].between(42.5, 44.5) & frame["lon"].between(-81.5, -78.5)).all():
        raise EngineError("snapshot contains coordinates outside the configured Southern Ontario sanity bounds")
    for optional_text_column in ("website", "phone", "email", "opening_hours", "brand"):
        if optional_text_column not in frame:
            frame[optional_text_column] = ""

    degraded: list[str] = ["listing_and_vacancy_signals_unavailable"]
    as_of = pd.Timestamp(str(config["date"]), tz="UTC") + pd.Timedelta(hours=23, minutes=59)
    fetched = pd.to_datetime(frame["fetched_at"], utc=True, errors="coerce")
    if fetched.isna().any():
        raise EngineError("snapshot has invalid fetched_at timestamps")
    snapshot_age = np.maximum((as_of - fetched).dt.total_seconds().to_numpy() / 86400.0, 0.0)
    max_age = float(config["freshness"]["maximum_snapshot_age_days"])
    if float(np.max(snapshot_age)) > max_age:
        message = f"snapshot_stale_{int(np.max(snapshot_age))}_days"
        degraded.append(message)
        if bool(config["freshness"]["fail_on_stale_snapshot"]):
            raise EngineError(f"snapshot age exceeds {max_age:g} days and fail_on_stale_snapshot is enabled")
    half_life = float(config["freshness"]["half_life_days"]["source_snapshot"])
    frame["snapshot_age_days"] = snapshot_age
    frame["freshness_score"] = np.exp(-math.log(2.0) * snapshot_age / half_life)

    coordinates = np.radians(frame[["lat", "lon"]].to_numpy(dtype=float))
    tree = BallTree(coordinates, metric="haversine")
    radius = float(config["geography"]["density_radius_km"]) / EARTH_RADIUS_KM
    local_counts = tree.query_radius(coordinates, r=radius, count_only=True) - 1
    frame["local_business_count"] = local_counts.astype(int)
    frame["local_density_score"] = _log_normalize(local_counts)

    same_counts = np.zeros(len(frame), dtype=int)
    for category in sorted(frame["category"].unique()):
        mask = frame["category"].eq(category).to_numpy()
        category_coords = coordinates[mask]
        category_tree = BallTree(category_coords, metric="haversine")
        same_counts[mask] = category_tree.query_radius(category_coords, r=radius, count_only=True) - 1
    denominator = np.maximum(local_counts, 1)
    saturation = np.clip(same_counts / denominator, 0.0, 1.0)
    frame["same_category_count"] = same_counts
    frame["competitive_saturation_proxy"] = saturation
    frame["low_competitive_saturation"] = 1.0 - saturation
    mix_count = float(config["signal_engineering"]["property_mix_full_density_count"])
    frame["property_mix_imbalance"] = (1.0 - saturation) * np.minimum(local_counts / mix_count, 1.0)

    anchor_mask = frame["is_anchor"].astype(str).str.lower().isin({"true", "1"}).to_numpy()
    if anchor_mask.any():
        anchor_tree = BallTree(coordinates[anchor_mask], metric="haversine")
        anchor_dist = anchor_tree.query(coordinates, k=1, return_distance=True)[0][:, 0] * EARTH_RADIUS_KM
        frame["anchor_distance_km"] = anchor_dist
        frame["anchor_proximity_score"] = np.exp(
            -anchor_dist / float(config["geography"]["anchor_decay_km"])
        )
    else:
        degraded.append("anchor_signal_unavailable")
        frame["anchor_distance_km"] = np.nan
        frame["anchor_proximity_score"] = 0.0

    road_paths = [Path(value) for value in config.get("roads_paths", [config["roads_path"]])]
    road_frames = [pd.read_csv(path) for path in road_paths if path.exists() and path.stat().st_size > 0]
    roads = pd.concat(road_frames, ignore_index=True) if road_frames else pd.DataFrame()
    if not roads.empty and {"lat", "lon"}.issubset(roads.columns):
        road_coords = np.radians(roads[["lat", "lon"]].to_numpy(dtype=float))
        road_tree = BallTree(road_coords, metric="haversine")
        road_dist = road_tree.query(coordinates, k=1, return_distance=True)[0][:, 0] * EARTH_RADIUS_KM
        frame["road_distance_km"] = road_dist
        frame["corridor_access_score"] = np.exp(
            -road_dist / float(config["geography"]["road_decay_km"])
        )
    else:
        degraded.append("major_road_proxy_unavailable")
        frame["road_distance_km"] = np.nan
        frame["corridor_access_score"] = 0.0

    edit_time = pd.to_datetime(frame["source_timestamp"], utc=True, errors="coerce")
    edit_age = np.maximum((as_of - edit_time).dt.total_seconds().to_numpy() / 86400.0, 0.0)
    edit_half_life = float(config["freshness"]["half_life_days"]["osm_element_edit"])
    recent_edit = np.exp(-math.log(2.0) * edit_age / edit_half_life)
    recent_edit[pd.isna(edit_time).to_numpy()] = 0.0
    frame["element_edit_age_days"] = edit_age
    frame["recent_edit_proxy"] = recent_edit

    start = config["start_location"]
    frame["start_distance_km"] = haversine_km(start["lat"], start["lon"], frame["lat"], frame["lon"])
    frame["source_reliability"] = pd.to_numeric(frame["source_reliability"], errors="coerce").fillna(0.5)
    frame, municipal_receipt = add_municipal_signals(frame, config, as_of)
    if municipal_receipt is None:
        degraded.append("municipal_open_data_unavailable")
    else:
        frame.attrs["municipal_receipt"] = municipal_receipt
    from signals import add_v5_signals

    frame, v5_degraded, v5_receipt = add_v5_signals(
        frame,
        config,
        feedback if feedback is not None else pd.DataFrame(columns=FEEDBACK_COLUMNS),
        as_of,
    )
    degraded.extend(v5_degraded)
    frame.attrs["v5_signal_receipt"] = v5_receipt
    # The denominator also includes listing/vacancy and direct ownership/lease evidence,
    # which are deliberately absent and therefore cannot score as covered.
    coverage = config["signal_engineering"]
    frame["signal_coverage"] = (
        float(coverage["coverage_base_classes"])
        + frame["road_distance_km"].notna().astype(float)
        + frame["anchor_distance_km"].notna().astype(float)
        + edit_time.notna().astype(float)
        + frame["municipal_match"].astype(float)
    ) / float(coverage["coverage_total_classes"])
    return frame, sorted(set(degraded))


def apply_pre_score_filters(
    frame: pd.DataFrame, config: dict[str, Any], feedback: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, int]]:
    counts: dict[str, int] = {"snapshot_loaded": int(len(frame))}
    work = frame[frame["municipality"].isin(config["municipalities"])].copy()
    counts["municipality_filter"] = int(len(work))
    work = work[~work["name"].map(appears_personal_name)]
    counts["privacy_business_entity_filter"] = int(len(work))
    work = work[work["category"].isin(config["asset_classes"])]
    work = work[~work["category"].isin(config.get("excluded_industries", []))]
    counts["asset_class_filter"] = int(len(work))
    if "operational_status" in work.columns:
        excluded_status = {
            str(value).strip().casefold()
            for value in config.get("excluded_operational_status", ["possibly_closed"])
        }
        work = work[~work["operational_status"].astype(str).str.strip().str.casefold().isin(excluded_status)]
    counts["operational_status_filter"] = int(len(work))
    if bool(config["require_complete_street_address"]):
        work = work[work["address_quality"].isin({"complete_with_postcode", "complete_street_address"})]
    counts["address_filter"] = int(len(work))
    work = work[work["start_distance_km"] <= float(config["max_travel_radius_km"])]
    counts["travel_radius_filter"] = int(len(work))

    excluded_names = {str(v).strip().casefold() for v in config.get("excluded_businesses", [])}
    previous_names = {str(v).strip().casefold() for v in config.get("previously_visited", [])}
    excluded_ids = {str(v).strip() for v in config.get("excluded_osm_ids", [])}
    work = work[
        ~work["name"].astype(str).str.casefold().isin(excluded_names | previous_names)
        & ~work["osm_id"].astype(str).isin(excluded_ids)
    ]
    counts["operator_exclusions"] = int(len(work))

    if not feedback.empty:
        learning = config["feedback_learning"]
        accepted_status = {str(value).upper() for value in learning["accepted_evidence_status"]}
        feedback = feedback[
            feedback["evidence_status"].astype(str).str.upper().isin(accepted_status)
            & ~_as_bool(feedback["quarantined"])
        ].copy()
        feedback_dates = pd.to_datetime(feedback["recorded_at"], utc=True, errors="coerce")
        as_of = pd.Timestamp(str(config["date"]), tz="UTC") + pd.Timedelta(days=1)
        recent = (
            _as_bool(feedback["visited"])
            & feedback_dates.notna()
            & ((as_of - feedback_dates).dt.total_seconds() / 86400.0 <= float(learning["visited_cooldown_days"]))
            & ~feedback["outcome"].astype(str).str.strip().str.casefold().isin({"not_home", "missed_visit"})
        )
        recent_ids = set(feedback.loc[recent, "osm_id"].astype(str))
        incorrect = feedback[_as_bool(feedback["incorrect_recommendation"])].groupby("osm_id").size()
        bad_ids = set(incorrect[incorrect >= int(learning["incorrect_exclusion_threshold"])].index.astype(str))
        work = work[~work["osm_id"].astype(str).isin(recent_ids | bad_ids)]
    counts["feedback_exclusions"] = int(len(work))
    return work, counts


def score_candidates(
    frame: pd.DataFrame,
    config: dict[str, Any],
    adjustments: dict[tuple[str, str], dict[str, float]],
) -> pd.DataFrame:
    weights_cfg = config["scoring_weights"]
    score_matrix: dict[str, np.ndarray] = {}
    prior_matrix: dict[str, np.ndarray] = {}
    signal_mix_matrix: dict[str, np.ndarray] = {}
    family_matrix: dict[str, dict[str, np.ndarray]] = {}
    contribution_matrix: dict[str, dict[str, np.ndarray]] = {}
    categories = frame["category"].astype(str).to_numpy()
    values = np.array([float(config["category_priors"][cat]["mandate_value"]) for cat in categories])
    reaches = np.array([float(config["category_priors"][cat]["reach"]) for cat in categories])

    for engine, signal_weights in config["engine_signal_weights"].items():
        priors = np.array(
            [
                adjustments.get((cat, engine), {}).get(
                    "adjusted", float(config["category_priors"][cat][engine])
                )
                for cat in categories
            ],
            dtype=float,
        )
        signal_mix = np.zeros(len(frame), dtype=float)
        for signal, weight in signal_weights.items():
            signal_values = priors if signal == "need_prior" else frame[SIGNAL_COLUMNS[signal]].to_numpy(dtype=float)
            signal_mix += float(weight) * signal_values
        available_signals = {
            "signal_mix": signal_mix,
            "adapted_prior": priors,
            "permit_intent_score": frame["permit_intent_score"].to_numpy(dtype=float),
            "market_change_score": frame["market_change_score"].to_numpy(dtype=float),
            "recent_edit_proxy": frame["recent_edit_proxy"].to_numpy(dtype=float),
            "category_reach": reaches,
            "local_density_score": frame["local_density_score"].to_numpy(dtype=float),
            "corridor_access_score": frame["corridor_access_score"].to_numpy(dtype=float),
            "low_competitive_saturation": frame["low_competitive_saturation"].to_numpy(dtype=float),
            "freshness_score": frame["freshness_score"].to_numpy(dtype=float),
            "permit_freshness_score": frame["permit_freshness_score"].to_numpy(dtype=float),
            "category_mandate_value": values,
            "lease_expiry_score": frame.get("lease_expiry_score", pd.Series(0.0, index=frame.index)).to_numpy(dtype=float),
            "transit_access_score": frame.get("transit_access_score", pd.Series(0.0, index=frame.index)).to_numpy(dtype=float),
            "vacancy_context_score": frame.get("vacancy_context_score", pd.Series(0.5, index=frame.index)).to_numpy(dtype=float),
            "corporate_playbook_fit": frame.get("corporate_playbook_fit", pd.Series(0.0, index=frame.index)).to_numpy(dtype=float),
            "normalized_travel_cost": np.clip(
                frame["start_distance_km"].to_numpy(dtype=float)
                / float(config["geography"]["travel_cost_normalization_km"]),
                0.0,
                1.0,
            ),
        }
        families: dict[str, np.ndarray] = {}
        for family, expression in config["scoring_families"].items():
            family_value = np.zeros(len(frame), dtype=float)
            for signal, weight in expression.items():
                if signal not in available_signals:
                    raise EngineError(f"unknown signal {signal!r} in scoring family {family!r}")
                family_value += float(weight) * available_signals[signal]
            families[family] = np.clip(family_value, 0.0, 1.0)
        family_weights = config["engine_family_weights"][engine]
        positive = np.zeros(len(frame), dtype=float)
        contributions: dict[str, np.ndarray] = {}
        for family, family_value in families.items():
            direction = -1.0 if family == "cost" else 1.0
            contribution = (
                direction
                * float(weights_cfg["priority_scale"])
                * float(family_weights[family])
                * family_value
            )
            contributions[family] = contribution
            positive += contribution
        score = positive
        score_matrix[engine] = score
        prior_matrix[engine] = priors
        signal_mix_matrix[engine] = signal_mix
        family_matrix[engine] = families
        contribution_matrix[engine] = contributions

    engines = [
        key for key in ENGINE_LABELS if _opportunity_family(key) in set(config["opportunity_types"])
    ]
    if not engines:
        raise EngineError("opportunity_types does not enable any scoring engine")
    raw_scores = np.column_stack([score_matrix[key] for key in engines])
    scores = raw_scores.copy()
    chain_controls = config["engine_eligibility"]["chain_operator"]
    chain_mask = frame.get("chain_flag", pd.Series(False, index=frame.index)).map(
        lambda value: bool(value) if isinstance(value, (bool, np.bool_)) else str(value).strip().casefold() in {"true", "1", "yes"}
    ).to_numpy(dtype=bool)
    blocked_enabled = [
        engine for engine in chain_controls["blocked_engines"] if engine in engines
    ]
    suppression_applied = (
        bool(chain_controls["enabled"]) and bool(blocked_enabled) and chain_mask.any()
    )
    if suppression_applied:
        if not set(engines).difference(blocked_enabled):
            raise EngineError(
                "enabled opportunity types leave chain operators with no eligible engine"
            )
        for engine in blocked_enabled:
            scores[chain_mask, engines.index(engine)] = -np.inf
    best_index = np.argmax(scores, axis=1)
    ordered = np.sort(scores, axis=1)
    best = ordered[:, -1]
    if len(engines) > 1:
        second = ordered[:, -2]
        margin_agreement = np.clip((best - second) / np.maximum(np.abs(best), 1.0), 0.0, 1.0)
    else:
        margin_agreement = np.zeros(len(frame), dtype=float)

    work = frame.copy()
    work["recommended_engine"] = np.array(engines, dtype=object)[best_index]
    work["engine_suppression_reason"] = np.where(
        chain_mask & suppression_applied,
        str(chain_controls["reason_label"]),
        "",
    )
    work["opportunity_type"] = work["recommended_engine"].map(ENGINE_LABELS)
    work["priority_score"] = best
    work["p_need"] = np.choose(best_index, [family_matrix[key]["intent"] for key in engines])
    work["p_reach"] = np.choose(best_index, [family_matrix[key]["reachability"] for key in engines])
    work["urgency_multiplier"] = 1.0 + np.choose(
        best_index, [family_matrix[key]["timing"] for key in engines]
    )
    work["mandate_value_index"] = values
    work["adapted_prior"] = np.choose(best_index, [prior_matrix[key] for key in engines])
    work["signal_mix"] = np.choose(best_index, [signal_mix_matrix[key] for key in engines])
    for family in config["scoring_families"]:
        work[f"family_{family}"] = np.choose(
            best_index, [family_matrix[key][family] for key in engines]
        )
        work[f"contribution_{family}"] = np.choose(
            best_index, [contribution_matrix[key][family] for key in engines]
        )

    probability_temperature = float(config["market_change"]["engine_probability_temperature"])
    shifted = (scores - scores.max(axis=1, keepdims=True)) / probability_temperature
    exp_scores = np.exp(shifted)
    probabilities = exp_scores / exp_scores.sum(axis=1, keepdims=True)
    for engine in ENGINE_LABELS:
        work[f"probability_{engine}"] = (
            probabilities[:, engines.index(engine)] if engine in engines else np.zeros(len(work))
        )

    signal_agreement: list[float] = []
    for row in work.itertuples(index=False):
        engine = getattr(row, "recommended_engine")
        profile = config["engine_signal_weights"][engine]
        components = []
        component_weights = []
        for signal, weight in profile.items():
            value = getattr(row, "adapted_prior") if signal == "need_prior" else getattr(row, SIGNAL_COLUMNS[signal])
            components.append(float(value))
            component_weights.append(float(weight))
        average = float(np.average(components, weights=component_weights))
        variance = float(np.average((np.array(components) - average) ** 2, weights=component_weights))
        signal_agreement.append(float(np.clip(1.0 - math.sqrt(variance), 0.0, 1.0)))
    agreement = (
        float(weights_cfg["agreement_margin_weight"]) * margin_agreement
        + float(weights_cfg["agreement_signal_weight"]) * np.array(signal_agreement)
    )
    work["agreement_score"] = agreement
    confidence_weights = config["confidence_weights"]
    work["confidence_score"] = np.clip(
        float(confidence_weights["agreement"]) * work["agreement_score"]
        + float(confidence_weights["freshness"]) * work["freshness_score"]
        + float(confidence_weights["reliability"]) * work["source_reliability"]
        + float(confidence_weights["coverage"]) * work["signal_coverage"],
        0.0,
        1.0,
    )
    bands = config["confidence_bands"]
    work["confidence_band"] = np.where(
        work["confidence_score"] >= float(bands["high"]),
        "High",
        np.where(work["confidence_score"] >= float(bands["medium"]), "Medium", "Low"),
    )
    for engine in ENGINE_LABELS:
        work[f"score_{engine}"] = score_matrix[engine]
    risk = config.get("risk_adjusted_ranking", {})
    uncertainty = np.maximum(1.0 - work["confidence_score"].to_numpy(dtype=float), float(risk.get("uncertainty_floor", 0.08)))
    work["uncertainty_index"] = uncertainty
    work["risk_adjusted_score"] = work["priority_score"].to_numpy(dtype=float) / uncertainty
    mode = str(risk.get("primary_mode", "expected_value"))
    if mode not in {"expected_value", "risk_adjusted"}:
        raise EngineError("risk_adjusted_ranking.primary_mode must be expected_value or risk_adjusted")
    work["ranking_score"] = (
        work["risk_adjusted_score"] if mode == "risk_adjusted" else work["priority_score"]
    )
    return work


def _opportunity_family(engine: str) -> str:
    return "leasing" if engine.startswith("leasing_") else engine


def apply_post_score_filters(
    frame: pd.DataFrame, config: dict[str, Any], counts: dict[str, int]
) -> tuple[pd.DataFrame, dict[str, int]]:
    allowed = set(config["opportunity_types"])
    work = frame[frame["recommended_engine"].map(_opportunity_family).isin(allowed)].copy()
    counts["opportunity_type_filter"] = int(len(work))
    work = work[work["confidence_score"] >= float(config["minimum_confidence"])]
    counts["minimum_confidence_filter"] = int(len(work))
    if len(work) < int(config["number_of_recommendations"]):
        binding = min(counts, key=counts.get)
        raise EngineError(
            f"only {len(work)} candidates remain; cannot produce 10 without fabrication. "
            f"Binding/lowest-count stage: {binding}={counts[binding]}."
        )
    return work, counts


def select_daily_territory(
    frame: pd.DataFrame, config: dict[str, Any]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    n = int(config["number_of_recommendations"])
    target_size = max(int(config["geography"]["cluster_target_size"]), n)
    n_clusters = max(1, int(math.ceil(len(frame) / target_size)))
    coords = frame[["lat", "lon"]].to_numpy(dtype=float)
    if n_clusters == 1:
        labels = np.zeros(len(frame), dtype=int)
    else:
        model = KMeans(n_clusters=n_clusters, random_state=int(config["seed"]), n_init=10)
        labels = model.fit_predict(coords)
    work = frame.copy()
    work["territory_cluster"] = labels
    start = config["start_location"]
    best_cluster = None
    best_utility = -float("inf")
    cluster_receipt: list[dict[str, Any]] = []
    constraints = config["selection_constraints"]
    rank_column = "ranking_score" if "ranking_score" in work.columns else "priority_score"

    def diverse_top(group: pd.DataFrame) -> pd.DataFrame:
        chosen: list[Any] = []
        address_counts: dict[str, int] = {}
        category_counts: dict[str, int] = {}
        engine_counts: dict[str, int] = {}
        for index, row in group.sort_values(
            [rank_column, "osm_id"], ascending=[False, True]
        ).iterrows():
            address = normalize_address_key(row["full_address"], row["municipality"])
            category = str(row["category"])
            engine = str(row["recommended_engine"])
            if address_counts.get(address, 0) >= int(constraints["max_per_address"]):
                continue
            if category_counts.get(category, 0) >= int(constraints["max_per_category"]):
                continue
            if engine_counts.get(engine, 0) >= int(constraints["max_per_engine"]):
                continue
            chosen.append(index)
            address_counts[address] = address_counts.get(address, 0) + 1
            category_counts[category] = category_counts.get(category, 0) + 1
            engine_counts[engine] = engine_counts.get(engine, 0) + 1
            if len(chosen) == n:
                break
        return group.loc[chosen].copy()

    for cluster, group in work.groupby("territory_cluster", sort=True):
        top = diverse_top(group)
        if top.empty:
            continue
        centroid_lat = float(top["lat"].mean())
        centroid_lon = float(top["lon"].mean())
        start_distance = float(haversine_km(start["lat"], start["lon"], centroid_lat, centroid_lon))
        utility = float(top[rank_column].sum()) - float(
            config["geography"]["cluster_start_penalty_per_km"]
        ) * start_distance
        eligible = len(top) == n
        cluster_receipt.append(
            {
                "cluster": int(cluster),
                "candidates": int(len(group)),
                "top_n_utility": round(utility, 6),
                "centroid_start_km": round(start_distance, 4),
                "eligible": bool(eligible),
            }
        )
        if eligible and utility > best_utility:
            best_cluster, best_utility = int(cluster), utility
    if best_cluster is None:
        raise EngineError("geographic clustering produced no cluster with 10 eligible candidates")
    selected = diverse_top(work[work["territory_cluster"] == best_cluster]).reset_index(drop=True)
    return selected, {
        "number_of_clusters": n_clusters,
        "chosen_cluster": best_cluster,
        "chosen_cluster_utility": round(best_utility, 6),
        "selection_constraints": constraints,
        "selected_address_counts": {
            str(key): int(value)
            for key, value in selected.assign(
                _address=selected.apply(
                    lambda row: normalize_address_key(row["full_address"], row["municipality"]), axis=1
                )
            )["_address"].value_counts().sort_index().items()
        },
        "selected_category_counts": {
            str(key): int(value) for key, value in selected["category"].value_counts().sort_index().items()
        },
        "clusters": cluster_receipt,
    }


def route_distance_km(order: Iterable[int], frame: pd.DataFrame, start: dict[str, Any]) -> float:
    total = 0.0
    current_lat, current_lon = float(start["lat"]), float(start["lon"])
    for index in order:
        row = frame.iloc[int(index)]
        total += float(haversine_km(current_lat, current_lon, row["lat"], row["lon"]))
        current_lat, current_lon = float(row["lat"]), float(row["lon"])
    return total


def optimize_route(frame: pd.DataFrame, config: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, float]]:
    start = config["start_location"]
    remaining = set(range(len(frame)))
    order: list[int] = []
    current_lat, current_lon = float(start["lat"]), float(start["lon"])
    while remaining:
        next_index = min(
            remaining,
            key=lambda idx: (
                float(haversine_km(current_lat, current_lon, frame.iloc[idx]["lat"], frame.iloc[idx]["lon"])),
                str(frame.iloc[idx]["osm_id"]),
            ),
        )
        order.append(next_index)
        remaining.remove(next_index)
        current_lat = float(frame.iloc[next_index]["lat"])
        current_lon = float(frame.iloc[next_index]["lon"])

    best_distance = route_distance_km(order, frame, start)
    improved = True
    while improved:
        improved = False
        for left in range(0, len(order) - 1):
            for right in range(left + 2, len(order) + 1):
                candidate = order[:left] + list(reversed(order[left:right])) + order[right:]
                distance = route_distance_km(candidate, frame, start)
                if distance < best_distance - 1e-9:
                    order, best_distance, improved = candidate, distance, True
    routed = frame.iloc[order].copy().reset_index(drop=True)
    routed["route_position"] = np.arange(1, len(routed) + 1)
    driving_km = best_distance * float(config["geography"]["driving_distance_multiplier"])
    minutes = (
        driving_km / float(config["geography"]["average_driving_speed_kmh"]) * 60.0
        + len(routed) * float(config["geography"]["dwell_minutes_per_stop"])
    )
    return routed, {
        "straight_line_route_km": round(best_distance, 3),
        "estimated_driving_km": round(driving_km, 3),
        "estimated_total_minutes": round(minutes, 1),
    }


def _top_signal_text(row: pd.Series, config: dict[str, Any]) -> str:
    profile = config["engine_signal_weights"][row["recommended_engine"]]
    values: dict[str, float] = {}
    for signal, weight in profile.items():
        value = row["adapted_prior"] if signal == "need_prior" else row[SIGNAL_COLUMNS[signal]]
        values[signal] = float(weight) * float(value)
    ordered = sorted(values.items(), key=lambda item: (-item[1], item[0]))[:3]
    return ", ".join(f"{SIGNAL_LABELS[key]} (+{value:.3f})" for key, value in ordered)


def build_representative_output(
    routed: pd.DataFrame, config: dict[str, Any], snapshot_hash: str
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _, row in routed.iterrows():
        engine = row["recommended_engine"]
        play = config["sales_playbook"][engine]
        top_signals = _top_signal_text(row, config)
        family_receipt = ", ".join(
            f"{family}={row[f'family_{family}']:.2f} ({row[f'contribution_{family}']:+.2f})"
            for family in config["scoring_families"]
        )
        reason = (
            f"{ENGINE_LABELS[engine]} is the highest-scoring engine. The strongest positive inputs are {top_signals}. "
            f"Objective terms: P(need)={row['p_need']:.2f}, P(reach)={row['p_reach']:.2f}, "
            f"mandate-value index={row['mandate_value_index']:.2f}, urgency={row['urgency_multiplier']:.2f}; "
            f"travel penalty reflects {row['start_distance_km']:.1f} km from the start. "
            f"Family scores and point contributions: {family_receipt}."
        )
        municipal_evidence = (
            f" MEASURED INDEPENDENT SOURCE: {row['municipal_match_type']} matched "
            f"{row['municipal_record_id']} ({row['municipal_event_date']}); "
            f"recent/baseline nearby permits={int(row['permit_count_recent'])}/{int(row['permit_count_baseline'])}, "
            f"rate ratio={row['permit_rate_ratio']:.2f}."
            if bool(row["municipal_match"])
            else " INDEPENDENT-SOURCE MATCH: none within the declared address/proximity rule."
        )
        signals = (
            f"MEASURED: {int(row['local_business_count'])} named commercial neighbours within "
            f"{config['geography']['density_radius_km']:.1f} km. MEASURED PROXY: nearest mapped major-road "
            f"centre is {row['road_distance_km']:.2f} km; nearest anchor is {row['anchor_distance_km']:.2f} km. "
            f"INFERRED: category×engine need prior={row['adapted_prior']:.2f}. PROXY: same-category saturation="
            f"{row['competitive_saturation_proxy']:.2f}. UNRELIABLE CHANGE PROXY: OSM element-edit recency="
            f"{row['recent_edit_proxy']:.2f}; an OSM edit is not evidence of a business event."
            f"{municipal_evidence} MARKET-CHANGE FLAG={str(bool(row['market_change_flag'])).lower()}."
        )
        confidence = (
            f"{row['confidence_band']} ({row['confidence_score']:.2f}) — agreement {row['agreement_score']:.2f}, "
            f"freshness {row['freshness_score']:.2f}, source reliability {row['source_reliability']:.2f}, "
            f"signal coverage {row['signal_coverage']:.2f}."
        )
        warnings = [
            "No verified listing, vacancy, ownership, lease-expiry, or decision-maker data is available; intent is inferred.",
            "OSM completeness and edit dates vary and should be confirmed in the field.",
        ]
        if not bool(row["municipal_match"]):
            warnings.append("No independent municipal row matched this location under the configured rule.")
        if not str(row.get("address_postcode", "")).strip():
            warnings.append("OSM did not supply a postal code; the street address and municipality are present.")
        rows.append(
            {
                "name": row["name"],
                "full address": row["full_address"],
                "municipality": row["municipality"],
                "category": row["category"],
                "most-likely opportunity type": ENGINE_LABELS[engine],
                "priority score": round(float(row["priority_score"]), 2),
                "confidence": confidence,
                "reasons": reason,
                "signals/evidence": signals,
                "data-source references": (
                    f"OSM {row['source_url']} | municipal {row['municipal_source_url']} | "
                    f"snapshot sha256:{snapshot_hash}"
                    if bool(row["municipal_match"])
                    else f"OSM {row['source_url']} | snapshot sha256:{snapshot_hash}"
                ),
                "recommended timing": config["sales_playbook"]["timing"][row["category"]],
                "conversation angle": (
                    f"For {row['name']} ({row['category']}), {play['conversation_angle']} "
                    f"Ground the opening in its {int(row['local_business_count'])}-location local commercial set, "
                    f"{row['anchor_distance_km']:.2f} km anchor distance, and {row['competitive_saturation_proxy']:.2f} saturation proxy."
                ),
                "field instruction": (
                    f"At {row['full_address']}, {play['field_instruction']} "
                    f"Verify source record {row['osm_id']} and capture lease expiry; municipal evidence="
                    f"{row['municipal_record_id'] or 'none'} dated {row['municipal_event_date'] or 'not available'}."
                ),
                "uncertainty/warning": " ".join(warnings),
                "route position": int(row["route_position"]),
            }
        )
    output = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    if output.shape != (10, 15):
        raise EngineError(f"daily output must be 10x15, got {output.shape}")
    if output.isna().any().any() or output.astype(str).apply(lambda col: col.str.strip().eq("")).any().any():
        raise EngineError("daily output contains a blank required field")
    return output


def write_offline_map(
    routed: pd.DataFrame,
    representative_output: pd.DataFrame,
    config: dict[str, Any],
    path: Path,
    territories: dict[str, Any] | None = None,
    universe: pd.DataFrame | None = None,
) -> None:
    center = [float(routed["lat"].mean()), float(routed["lon"].mean())]
    fmap = folium.Map(location=center, zoom_start=13, tiles=None, control_scale=True, prefer_canvas=True)
    title = html.escape(f"{config['representative']} — {config['date']} CRE field route")
    fmap.get_root().html.add_child(
        Element(
            f'<div style="position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:9999;'
            f'background:#0f2942;color:white;padding:10px 16px;border-radius:6px;font:600 16px Arial;'
            f'box-shadow:0 2px 8px #0004">{title}</div>'
        )
    )
    if territories:
        folium.GeoJson(
            territories,
            name="Representative territories",
            style_function=lambda feature: {
                "color": "#475569",
                "weight": 2,
                "fillColor": "#94a3b8",
                "fillOpacity": 0.12,
            },
            tooltip=folium.GeoJsonTooltip(fields=["representative", "candidate_count"]),
        ).add_to(fmap)
    if universe is not None and not universe.empty:
        universe_layer = folium.FeatureGroup(name="All scored candidates (canvas)", show=False)
        routed_ids = set(routed["osm_id"].astype(str))
        for row in universe.itertuples(index=False):
            if str(row.osm_id) in routed_ids:
                continue
            folium.CircleMarker(
                [float(row.lat), float(row.lon)],
                radius=2,
                color="#64748b",
                weight=0,
                fill=True,
                fill_color="#64748b",
                fill_opacity=0.42,
                tooltip=f"{html.escape(str(row.name))} — {html.escape(str(row.municipality))}",
            ).add_to(universe_layer)
        universe_layer.add_to(fmap)
    notes_path = Path(config.get("location_notes_path", "data/location_notes.json"))
    location_notes = (
        json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else {}
    )
    start = config["start_location"]
    start_icon = folium.DivIcon(
        html='<div style="background:#111827;color:white;border:3px solid white;border-radius:50%;width:32px;'
        'height:32px;line-height:26px;text-align:center;font:bold 14px Arial;box-shadow:0 1px 5px #0008">S</div>',
        icon_size=(32, 32),
        icon_anchor=(16, 16),
    )
    folium.Marker(
        [float(start["lat"]), float(start["lon"])],
        icon=start_icon,
        tooltip=f"Start: {start['name']}",
    ).add_to(fmap)
    colors = {
        "buyer": "#2563eb",
        "seller": "#dc2626",
        "investor": "#7c3aed",
        "leasing_landlord": "#d97706",
        "leasing_tenant": "#059669",
    }
    route_points = [[float(start["lat"]), float(start["lon"])]]
    for index, row in routed.iterrows():
        output = representative_output.iloc[index]
        route_points.append([float(row["lat"]), float(row["lon"])])
        color = colors[row["recommended_engine"]]
        number = int(row["route_position"])
        marker_html = (
            f'<div style="background:{color};color:white;border:3px solid white;border-radius:50%;width:32px;'
            f'height:32px;line-height:26px;text-align:center;font:bold 14px Arial;box-shadow:0 1px 5px #0008">{number}</div>'
        )
        popup = (
            f"<div style='font:13px Arial;width:340px'><b>{html.escape(str(output['name']))}</b><br>"
            f"{html.escape(str(output['full address']))}<br><b>{html.escape(str(output['most-likely opportunity type']))}</b>"
            f" · score {float(output['priority score']):.2f}<hr>{html.escape(str(output['conversation angle']))}<br><br>"
            f"<a href='{html.escape(str(row['source_url']))}'>Open OSM source record</a>"
            f"<br><b>Saved note:</b> {html.escape(str(location_notes.get(str(row['osm_id']), 'None')))}</div>"
        )
        folium.Marker(
            [float(row["lat"]), float(row["lon"])],
            icon=folium.DivIcon(html=marker_html, icon_size=(32, 32), icon_anchor=(16, 16)),
            tooltip=f"{number}. {row['name']} — {ENGINE_LABELS[row['recommended_engine']]}",
            popup=folium.Popup(popup, max_width=380),
        ).add_to(fmap)
    folium.PolyLine(route_points, color="#0f2942", weight=4, opacity=0.82, dash_array="8 6").add_to(fmap)
    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.fit_bounds(route_points, padding=(40, 40))
    fmap.get_root().html.add_child(
        Element(
            '<div style="position:fixed;bottom:8px;left:8px;z-index:9999;background:white;padding:6px 9px;'
            'border:1px solid #cbd5e1;border-radius:4px;font:11px Arial">Offline geometry view — no basemap tiles. '
            'Data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>, ODbL.</div>'
        )
    )
    fmap.save(path)
    _inline_folium_dependencies(path)


def write_online_map(offline_path: Path, online_path: Path, territories: dict[str, Any]) -> None:
    """Create an online satellite/drawing variant without weakening the offline artifact."""
    page = offline_path.read_text(encoding="utf-8")
    page = page.replace(
        "Offline geometry view — no basemap tiles.",
        "Online satellite view — internet connection required for Esri imagery.",
    )
    match = re.search(r"var (map_[a-z0-9]+) = L\.map", page)
    if not match:
        raise EngineError("could not identify Leaflet map variable for online map")
    map_name = match.group(1)
    dependencies = (
        '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.css">\n'
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.js"></script>\n'
    )
    page = page.replace("</head>", dependencies + "</head>")
    territory_json = json.dumps(territories, ensure_ascii=False)
    controls = f"""
<div id="v3-map-tools" style="position:fixed;top:70px;right:12px;z-index:10000;background:white;padding:9px;border:1px solid #94a3b8;border-radius:5px;font:12px Arial">
  <b>Territory drawing</b><br><button id="export-drawings">Export GeoJSON</button>
  <label style="display:block;margin-top:6px">Import <input id="import-drawings" type="file" accept=".json,.geojson"></label>
  <span>Draw/edit polygons; notes save in this browser.</span>
</div>
<script>
(function() {{
  var map = {map_name};
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
    maxZoom: 19,
    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community'
  }}).addTo(map);
  var editable = new L.FeatureGroup().addTo(map);
  L.geoJSON({territory_json}, {{onEachFeature: function(feature, layer) {{ editable.addLayer(layer); }}}});
  var saved = localStorage.getItem('cre-territory-drawings-v3');
  if (saved) L.geoJSON(JSON.parse(saved), {{onEachFeature: function(feature, layer) {{
    layer.feature = feature; editable.addLayer(layer); if (feature.properties && feature.properties.note) layer.bindPopup(feature.properties.note);
  }}}});
  map.addControl(new L.Control.Draw({{edit: {{featureGroup: editable}}, draw: {{polyline: false, marker: false, circle: false, circlemarker: false}}}}));
  function persist() {{ localStorage.setItem('cre-territory-drawings-v3', JSON.stringify(editable.toGeoJSON())); }}
  map.on(L.Draw.Event.CREATED, function(event) {{
    var note = window.prompt('Polygon note (stored only in this browser):', '') || '';
    event.layer.feature = {{type: 'Feature', properties: {{note: note}}}};
    if (note) event.layer.bindPopup(note); editable.addLayer(event.layer); persist();
  }});
  map.on(L.Draw.Event.EDITED, persist); map.on(L.Draw.Event.DELETED, persist);
  document.getElementById('export-drawings').onclick = function() {{
    var blob = new Blob([JSON.stringify(editable.toGeoJSON(), null, 2)], {{type: 'application/geo+json'}});
    var link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = 'territory-drawings.geojson'; link.click(); URL.revokeObjectURL(link.href);
  }};
  document.getElementById('import-drawings').onchange = function(event) {{
    var reader = new FileReader(); reader.onload = function() {{ L.geoJSON(JSON.parse(reader.result), {{onEachFeature: function(feature, layer) {{ layer.feature = feature; editable.addLayer(layer); }}}}); persist(); }};
    if (event.target.files[0]) reader.readAsText(event.target.files[0]);
  }};
}})();
</script>
"""
    page = page.replace("</html>", controls + "</html>")
    online_path.write_text(page, encoding="utf-8")


def _inline_folium_dependencies(path: Path) -> None:
    asset_dir = Path("assets/map")
    required = {
        "leaflet.js": asset_dir / "leaflet.js",
        "leaflet.css": asset_dir / "leaflet.css",
        "jquery": asset_dir / "jquery-3.7.1.min.js",
    }
    missing = [str(asset) for asset in required.values() if not asset.exists()]
    if missing:
        raise EngineError(f"offline map assets are missing: {missing}")
    page = path.read_text(encoding="utf-8")

    def script_sub(match: re.Match[str]) -> str:
        url = match.group(1)
        if "leaflet@1.9.3/dist/leaflet.js" in url:
            return f"<script>{required['leaflet.js'].read_text(encoding='utf-8')}</script>"
        if "jquery-3.7.1.min.js" in url:
            return f"<script>{required['jquery'].read_text(encoding='utf-8')}</script>"
        return ""

    def css_sub(match: re.Match[str]) -> str:
        url = match.group(1)
        if "leaflet@1.9.3/dist/leaflet.css" in url:
            return f"<style>{required['leaflet.css'].read_text(encoding='utf-8')}</style>"
        return ""

    page = re.sub(r'<script src="(https?://[^"]+)"></script>', script_sub, page)
    page = re.sub(r'<link rel="stylesheet" href="(https?://[^"]+)"\s*/?>', css_sub, page)
    if re.search(r'<script[^>]+src="https?://|<link[^>]+href="https?://', page):
        raise EngineError("map still contains remote runtime dependencies after inlining")
    page = "\n".join(line.rstrip() for line in page.splitlines()) + "\n"
    path.write_text(page, encoding="utf-8")


def build_terminal_candidate_export(
    universe_scored: pd.DataFrame,
    routed: pd.DataFrame,
    eligible_ids: set[str],
    tier_by_municipality: dict[str, int],
) -> pd.DataFrame:
    """Export exact full-universe evidence without changing the workbook contract."""

    export = universe_scored.copy()
    families = ("fit", "intent", "reachability", "timing", "mandate_value", "cost")
    required = {"osm_id", "ranking_score", "municipality"}
    required.update(f"family_{family}" for family in families)
    required.update(f"contribution_{family}" for family in families)
    missing = sorted(required.difference(export.columns))
    if missing:
        raise EngineError(f"Terminal candidate evidence is missing exact columns: {missing}")
    if export["osm_id"].astype(str).duplicated().any():
        raise EngineError("Terminal candidate evidence contains duplicate osm_id values")
    route_lookup = routed.set_index("osm_id")["route_position"].to_dict()
    export["IN_ROUTE"] = export["osm_id"].astype(str).isin(route_lookup)
    export["route_position"] = (
        export["osm_id"].astype(str).map(route_lookup).fillna(0).astype(int)
    )
    export["eligible_for_daily_selection"] = export["osm_id"].astype(str).isin(eligible_ids)
    export["rank"] = export["ranking_score"].rank(method="first", ascending=False).astype(int)
    export["coverage_tier"] = (
        export["municipality"].map(tier_by_municipality).fillna(2).astype(int)
    )
    stable_columns = [
        "rank", "IN_ROUTE", "route_position", "osm_id", "name", "full_address",
        "address_quality", "municipality", "coverage_tier", "category", "recommended_engine",
        "priority_score", "risk_adjusted_score", "uncertainty_index", "confidence_score",
        "confidence_band", "eligible_for_daily_selection", "lat", "lon", "lease_expiry_date",
        "lease_expiry_score", "transit_distance_km", "transit_access_score",
        "vacancy_context_status", "vacancy_context_score", "chain_flag", "chain_basis",
        "website", "phone", "source_url", "fetched_at", "source_timestamp",
        "source_reliability", "snapshot_age_days", "freshness_score",
        "municipal_source_url", "municipal_match",
        "municipal_match_type", "municipal_record_id", "municipal_event_date",
        "municipal_fetched_at", "municipal_source_modified_at",
        "local_business_count", "local_density_score", "corridor_access_score",
        "competitive_saturation_proxy", "permit_count_recent", "permit_count_baseline",
        "permit_rate_ratio", "market_change_score", "market_change_flag", "p_need", "p_reach",
        "mandate_value_index",
        "engine_suppression_reason",
    ]
    stable_columns.extend(f"probability_{engine}" for engine in ENGINE_LABELS)
    for family in families:
        stable_columns.extend([f"family_{family}", f"contribution_{family}"])
    columns = [column for column in stable_columns if column in export.columns]
    return export.sort_values(["rank", "osm_id"], kind="mergesort")[columns].reset_index(drop=True)


def build_address_quality_report(
    candidates: pd.DataFrame, municipalities: list[str]
) -> pd.DataFrame:
    """Report address completeness for every configured city, including zeroes."""

    work = candidates.copy()
    quality = work.get("address_quality", pd.Series("", index=work.index)).astype(str).str.casefold()
    address = work.get("full_address", pd.Series("", index=work.index)).astype(str).str.strip()
    work["_complete"] = quality.str.startswith("complete")
    work["_missing"] = address.eq("")
    work["_partial"] = ~(work["_complete"] | work["_missing"])
    fetched = pd.to_datetime(
        work.get("fetched_at", pd.Series("", index=work.index)), utc=True, errors="coerce"
    )
    work["_fetched"] = fetched
    grouped = work.groupby("municipality", sort=True).agg(
        candidate_rows=("osm_id", "size"),
        complete_address_rows=("_complete", "sum"),
        partial_address_rows=("_partial", "sum"),
        missing_address_rows=("_missing", "sum"),
        oldest_source_fetch=("_fetched", "min"),
        newest_source_fetch=("_fetched", "max"),
    )
    grouped = grouped.reindex([str(value) for value in municipalities])
    for column in (
        "candidate_rows",
        "complete_address_rows",
        "partial_address_rows",
        "missing_address_rows",
    ):
        grouped[column] = grouped[column].fillna(0).astype(int)
    grouped["complete_address_rate"] = np.where(
        grouped["candidate_rows"].gt(0),
        grouped["complete_address_rows"] / grouped["candidate_rows"],
        0.0,
    ).round(6)
    for column in ("oldest_source_fetch", "newest_source_fetch"):
        grouped[column] = grouped[column].map(
            lambda value: "" if pd.isna(value) else value.isoformat()
        )
    return grouped.reset_index(names="municipality")


def execute_engine(config_path: str | Path = "config.yaml", write_outputs: bool = True) -> RunResult:
    config_path = Path(config_path)
    config = load_config(config_path)
    snapshot_hash = sha256_file(config["snapshot_path"])
    feedback = read_feedback(config["feedback_path"])
    all_candidates, degraded = load_and_engineer(config, feedback)
    feedback_path = Path(config["feedback_path"])
    road_paths = [Path(value) for value in config.get("roads_paths", [config["roads_path"]])]
    filtered, counts = apply_pre_score_filters(all_candidates, config, feedback)
    adjustments = feedback_prior_adjustments(config, feedback)
    universe_base = all_candidates[
        all_candidates["municipality"].isin(config["municipalities"])
        & all_candidates["category"].isin(config["asset_classes"])
        & ~all_candidates["name"].map(appears_personal_name)
    ].copy()
    universe_scored = score_candidates(universe_base, config, adjustments)
    scored = score_candidates(filtered, config, adjustments)
    engine_winner_counts = {
        str(key): int(value) for key, value in scored["recommended_engine"].value_counts().sort_index().items()
    }
    scored, counts = apply_post_score_filters(scored, config, counts)
    territory, cluster_manifest = select_daily_territory(scored, config)
    counts["chosen_territory_cluster"] = int(len(territory))
    routed, route_manifest = optimize_route(territory, config)
    representative_output = build_representative_output(routed, config, snapshot_hash)

    from operations import (
        balanced_territories,
        build_day_schedule,
        build_leads_export,
        build_week_plan,
        write_geojson,
        write_ics,
    )

    day_schedule = build_day_schedule(routed, config)
    week_plan = build_week_plan(scored, config, feedback)
    territories, _legacy_assignments = balanced_territories(scored, config)
    from people import assign_territories, build_rep_daily_routes, load_reps, manager_rollup

    rep_profiles, rep_settings = load_reps(str(config.get("reps_path", "reps.yaml")))
    territory_assignments = assign_territories(
        scored,
        rep_profiles,
        region=str(rep_settings.get("region", "Southern Ontario")),
        per_rep=25,
    )
    rep_daily_routes = build_rep_daily_routes(territory_assignments, daily_count=10)
    manager_rollup_frame, review_queue = manager_rollup(territory_assignments, feedback)
    leads_export = build_leads_export(routed, config)
    interaction_timeline = feedback.sort_values(
        ["recorded_at", "representative", "osm_id"]
    ).reset_index(drop=True)

    route_lookup = routed.set_index("osm_id")["route_position"].to_dict()
    eligible_ids = set(scored["osm_id"].astype(str))
    default_coverage_tier = int(config["geography"]["default_coverage_tier"])
    tier_lookup = {
        str(municipality): int(
            pd.to_numeric(
                group.get(
                    "coverage_tier",
                    pd.Series(default_coverage_tier, index=group.index),
                ),
                errors="coerce",
            )
            .fillna(default_coverage_tier)
            .min()
        )
        for municipality, group in universe_scored.groupby("municipality", sort=True)
    }
    terminal_candidate_export = build_terminal_candidate_export(
        universe_scored, routed, eligible_ids, tier_lookup
    )
    address_quality_report = build_address_quality_report(
        terminal_candidate_export, list(config["municipalities"])
    )
    candidate_columns = [
        "rank", "IN_ROUTE", "route_position", "osm_id", "name", "full_address", "municipality",
        "coverage_tier", "category", "recommended_engine", "priority_score", "risk_adjusted_score",
        "uncertainty_index", "confidence_score", "confidence_band", "eligible_for_daily_selection",
        "lease_expiry_date", "lease_expiry_score", "transit_distance_km", "transit_access_score",
        "vacancy_context_status", "vacancy_context_score", "chain_flag", "chain_basis", "website", "phone",
        "source_url", "municipal_source_url",
    ]
    candidate_export = terminal_candidate_export[candidate_columns].copy()

    intel_rows = []
    for _, row in routed.sort_values("route_position").iterrows():
        contributions = {family: float(row[f"contribution_{family}"]) for family in config["scoring_families"] if family != "cost"}
        strongest = max(contributions, key=contributions.get)
        weakest = min(contributions, key=contributions.get)
        raw_website = row.get("website", "")
        website = "" if pd.isna(raw_website) else str(raw_website).strip()
        if website.casefold() in {"nan", "none", "null"}:
            website = ""
        research = [f"Verify OSM record {row['source_url']}"]
        research.append(f"Review business website {website}" if website else f"Find and verify the official website for {row['name']}")
        research.extend([
            f"Search LinkedIn for the company page, not an individual: {row['name']}",
            f"Review public business reviews for space or access themes at {row['full_address']}",
            f"Check {row['municipality']} BIA/news sources for this exact operating name",
        ])
        intel_rows.append(
            {
                "route_position": int(row["route_position"]),
                "osm_id": row["osm_id"],
                "business": row["name"],
                "address": row["full_address"],
                "recommended_engine": row["recommended_engine"],
                "priority_score": round(float(row["priority_score"]), 3),
                "risk_adjusted_score": round(float(row["risk_adjusted_score"]), 3),
                "strongest_consensus": f"{strongest} contributes {contributions[strongest]:+.2f} points; local density={int(row['local_business_count'])}, transit={row['transit_distance_km']:.2f} km",
                "biggest_gap": f"{weakest} contributes {contributions[weakest]:+.2f}; vacancy status={row['vacancy_context_status']}; expiry={row['lease_expiry_date'] or 'not captured'}",
                "chain_playbook": "Corporate playbook: verify local-vs-corporate real-estate authority." if bool(row["chain_flag"]) else "Local playbook: verify the on-site property decision-maker.",
                "permit_specific": f"{row['municipal_record_id'] or 'no matched permit/licence'} | {row['municipal_event_date'] or 'no source date'}",
                "research_steps": " | ".join(research),
            }
        )
    intel = pd.DataFrame(intel_rows)
    expiry_dataset = feedback[
        feedback.get("lease_expiry_date", pd.Series("", index=feedback.index)).astype(str).str.strip().ne("")
        & feedback["evidence_status"].astype(str).str.upper().eq("FIELD_OBSERVED")
        & ~feedback["quarantined"].astype(str).str.casefold().isin({"true", "1", "yes"})
    ][["recorded_at", "representative", "osm_id", "business_name", "category", "lease_expiry_date", "evidence_status"]].copy()

    from market_change import detect_market_changes

    current_snapshot = pd.read_csv(config["snapshot_path"])
    previous_path = Path(config.get("previous_snapshot_path") or "")
    previous_snapshot = (
        pd.read_csv(previous_path) if str(previous_path) and previous_path.is_file() else None
    )
    municipal = pd.read_csv(config["municipal_path"], low_memory=False)
    market_changes, market_change_receipt = detect_market_changes(
        current_snapshot, previous_snapshot, municipal, config
    )

    snapshot = pd.read_csv(config["snapshot_path"], usecols=["osm_id"])
    join_count = int(routed[["osm_id"]].merge(snapshot, on="osm_id", how="inner", validate="one_to_one").shape[0])
    if join_count != len(routed):
        raise EngineError(f"snapshot join verification failed: {join_count}/{len(routed)}")
    if routed["osm_id"].duplicated().any():
        raise EngineError("duplicate recommendation detected")

    manifest = {
        "run_date": str(config["date"]),
        "generated_at": f"{config['date']}T{config['run_time_local']}",
        "representative": config["representative"],
        "config_sha256": canonical_config_hash(config),
        "snapshot_sha256": snapshot_hash,
        "snapshot_path": str(config["snapshot_path"]),
        "roads": [
            {"path": str(path), "sha256": sha256_file(path)}
            for path in road_paths
            if path.exists()
        ],
        "municipal_join": all_candidates.attrs.get("municipal_receipt"),
        "v5_signals": all_candidates.attrs.get("v5_signal_receipt"),
        "feedback_sha256": sha256_file(feedback_path) if feedback_path.exists() else None,
        "feedback_path": str(feedback_path),
        "feedback_rows": int(len(feedback)),
        "seed": int(config["seed"]),
        "candidate_counts": counts,
        "degraded_sources": degraded,
        "territory": cluster_manifest,
        "route": route_manifest,
        "snapshot_join_verified": join_count,
        "recommendation_osm_ids": routed["osm_id"].tolist(),
        "priority_scores_route_order": [round(float(value), 8) for value in routed["priority_score"]],
        "feedback_adjustments_applied": {
            f"{category}|{engine}": values for (category, engine), values in sorted(adjustments.items())
        },
        "eligible_engine_winner_counts": engine_winner_counts,
        "selected_engine_winner_counts": {
            str(key): int(value)
            for key, value in routed["recommended_engine"].value_counts().sort_index().items()
        },
        "market_change_flags_selected": int(routed["market_change_flag"].astype(bool).sum()),
        "market_change_detection": market_change_receipt,
        "operations": {
            "day_schedule_rows": int(len(day_schedule)),
            "day_schedule_within_workday": bool(day_schedule["within_workday"].all()),
            "week_plan_rows": int(len(week_plan)),
            "week_plan_business_days": int(week_plan["plan_date"].nunique()),
            "week_plan_constraints_relaxed": bool(
                week_plan.attrs.get("concentration_constraints_relaxed", False)
            ),
            "resurfaced_visits": int(week_plan["resurfaced"].astype(bool).sum()),
            "overdue_follow_ups": int(week_plan["overdue_follow_up"].astype(bool).sum()),
            "territory_representative_counts": {
                str(key): int(value)
                for key, value in territory_assignments["territory_representative"]
                .value_counts()
                .sort_index()
                .items()
            },
            "crm_export_rows": int(len(leads_export)),
            "interaction_timeline_rows": int(len(interaction_timeline)),
            "full_candidate_universe_rows": int(len(candidate_export)),
            "terminal_candidate_evidence_rows": int(len(terminal_candidate_export)),
            "intel_rows": int(len(intel)),
            "assignment_zero_overlap": not territory_assignments["osm_id"].duplicated().any(),
            "assignment_load_range": int(territory_assignments.groupby("territory_representative").size().max() - territory_assignments.groupby("territory_representative").size().min()),
            "rep_daily_route_rows": int(len(rep_daily_routes)),
            "rep_daily_route_counts": {
                str(key): int(value)
                for key, value in rep_daily_routes.groupby("territory_representative")["osm_id"].nunique().sort_index().items()
            },
            "rep_daily_routes_zero_overlap": not rep_daily_routes["osm_id"].duplicated().any(),
        },
    }
    output_dir = Path("outputs") / str(config["date"])
    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        representative_output.to_csv(output_dir / "daily_list.csv", index=False, lineterminator="\n")
        day_schedule.to_csv(output_dir / "day_schedule.csv", index=False, lineterminator="\n")
        week_plan.to_csv(output_dir / "week_plan.csv", index=False, lineterminator="\n")
        leads_export.to_csv(output_dir / "leads_export.csv", index=False, lineterminator="\n")
        candidate_export.to_csv(output_dir / "candidates.csv", index=False, lineterminator="\n")
        terminal_candidate_export.to_csv(
            output_dir / "terminal_candidates.csv", index=False, lineterminator="\n"
        )
        address_quality_report.to_csv(
            output_dir / "address_quality_report.csv", index=False, lineterminator="\n"
        )
        intel.to_csv(output_dir / "intel.csv", index=False, lineterminator="\n")
        expiry_dataset.to_csv(output_dir / "lease_expiries.csv", index=False, lineterminator="\n")
        manager_rollup_frame.to_csv(output_dir / "manager_rollup.csv", index=False, lineterminator="\n")
        review_queue.to_csv(output_dir / "review_queue.csv", index=False, lineterminator="\n")
        territory_assignments.to_csv(
            output_dir / "territory_assignments.csv", index=False, lineterminator="\n"
        )
        rep_daily_routes.to_csv(output_dir / "rep_daily_routes.csv", index=False, lineterminator="\n")
        interaction_timeline.to_csv(
            output_dir / "interaction_timeline.csv", index=False, lineterminator="\n"
        )
        write_geojson(territories, output_dir / "territories.geojson")
        write_ics(day_schedule, output_dir / "daily_route.ics", str(config["representative"]))
        write_offline_map(
            routed, representative_output, config, output_dir / "daily_map.html", territories, universe_scored
        )
        write_online_map(
            output_dir / "daily_map.html", output_dir / "daily_map_online.html", territories
        )
        (output_dir / "run_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        market_changes.to_csv(output_dir / "market_changes.csv", index=False, lineterminator="\n")
        internal_columns = [
            "osm_id",
            "name",
            "category",
            "recommended_engine",
            "lat",
            "lon",
            "priority_score",
            "confidence_score",
            "route_position",
            "p_need",
            "p_reach",
            "mandate_value_index",
            "local_business_count",
            "local_density_score",
            "corridor_access_score",
            "competitive_saturation_proxy",
            "municipal_match",
            "municipal_match_type",
            "municipal_record_id",
            "municipal_source_url",
            "permit_count_recent",
            "permit_count_baseline",
            "permit_rate_ratio",
            "market_change_score",
            "market_change_flag",
        ]
        internal_columns.extend(
            f"probability_{engine}" for engine in ENGINE_LABELS
        )
        for family in config["scoring_families"]:
            internal_columns.extend([f"family_{family}", f"contribution_{family}"])
        routed[internal_columns].to_csv(output_dir / "audit_candidates.csv", index=False, lineterminator="\n")
    return RunResult(representative_output, routed, manifest, output_dir)
