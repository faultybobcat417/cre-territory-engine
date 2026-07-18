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
    "failure_reason",
    "notes",
    "evidence_status",
]


class EngineError(RuntimeError):
    """Raised for operator-actionable configuration or data failures."""


@dataclass
class RunResult:
    recommendations: pd.DataFrame
    internal_recommendations: pd.DataFrame
    manifest: dict[str, Any]
    output_dir: Path


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise EngineError("config file must contain a YAML mapping")
    required = {
        "date",
        "representative",
        "snapshot_path",
        "start_location",
        "municipalities",
        "max_travel_radius_km",
        "number_of_recommendations",
        "engine_signal_weights",
        "category_priors",
        "seed",
    }
    missing = sorted(required.difference(config))
    if missing:
        raise EngineError(f"config is missing required keys: {missing}")
    if int(config["number_of_recommendations"]) != 10:
        raise EngineError("this assignment build requires number_of_recommendations: 10")
    engines = set(ENGINE_LABELS)
    if set(config["engine_signal_weights"]) != engines:
        raise EngineError(f"engine_signal_weights must define exactly {sorted(engines)}")
    for engine, weights in config["engine_signal_weights"].items():
        if abs(sum(float(v) for v in weights.values()) - 1.0) > 1e-8:
            raise EngineError(f"signal weights for {engine} must sum to 1.0")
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
    feedback = feedback[feedback["evidence_status"].astype(str).str.upper().isin(accepted_status)]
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


def load_and_engineer(config: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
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

    degraded: list[str] = ["municipal_open_data_not_ingested", "listing_and_vacancy_signals_unavailable"]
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
    frame["property_mix_imbalance"] = (1.0 - saturation) * np.minimum(local_counts / 8.0, 1.0)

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

    roads_path = Path(config["roads_path"])
    if roads_path.exists() and roads_path.stat().st_size > 0:
        roads = pd.read_csv(roads_path)
    else:
        roads = pd.DataFrame()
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
    # The denominator also includes listing/vacancy and direct ownership/lease evidence,
    # which are deliberately absent in this prototype and therefore cannot score as covered.
    frame["signal_coverage"] = (
        4.0
        + frame["road_distance_km"].notna().astype(float)
        + frame["anchor_distance_km"].notna().astype(float)
        + edit_time.notna().astype(float)
    ) / 9.0
    return frame, sorted(set(degraded))


def apply_pre_score_filters(
    frame: pd.DataFrame, config: dict[str, Any], feedback: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, int]]:
    counts: dict[str, int] = {"snapshot_loaded": int(len(frame))}
    work = frame[frame["municipality"].isin(config["municipalities"])].copy()
    counts["municipality_filter"] = int(len(work))
    work = work[work["category"].isin(config["asset_classes"])]
    work = work[~work["category"].isin(config.get("excluded_industries", []))]
    counts["asset_class_filter"] = int(len(work))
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
        ].copy()
        feedback_dates = pd.to_datetime(feedback["recorded_at"], utc=True, errors="coerce")
        as_of = pd.Timestamp(str(config["date"]), tz="UTC") + pd.Timedelta(days=1)
        recent = (
            _as_bool(feedback["visited"])
            & feedback_dates.notna()
            & ((as_of - feedback_dates).dt.total_seconds() / 86400.0 <= float(learning["visited_cooldown_days"]))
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
    need_matrix: dict[str, np.ndarray] = {}
    reach_matrix: dict[str, np.ndarray] = {}
    urgency_matrix: dict[str, np.ndarray] = {}
    prior_matrix: dict[str, np.ndarray] = {}
    signal_mix_matrix: dict[str, np.ndarray] = {}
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
        need = np.clip(
            priors
            * (
                float(weights_cfg["need_base_multiplier"])
                + float(weights_cfg["need_signal_multiplier"]) * signal_mix
            ),
            float(weights_cfg["probability_floor"]),
            float(weights_cfg["probability_ceiling"]),
        )
        reach = np.clip(
            reaches
            * (
                float(weights_cfg["reach_base_multiplier"])
                + float(weights_cfg["reach_density_weight"]) * frame["local_density_score"].to_numpy()
                + float(weights_cfg["reach_accessibility_weight"]) * frame["corridor_access_score"].to_numpy()
                - float(weights_cfg["reach_saturation_weight"])
                * frame["competitive_saturation_proxy"].to_numpy()
            ),
            float(weights_cfg["probability_floor"]),
            float(weights_cfg["probability_ceiling"]),
        )
        urgency = (
            1.0
            + float(weights_cfg["urgency_recent_weight"]) * frame["recent_edit_proxy"].to_numpy()
            + float(weights_cfg["urgency_imbalance_weight"]) * frame["property_mix_imbalance"].to_numpy()
        )
        score = (
            float(weights_cfg["priority_scale"]) * need * reach * values * urgency
            - float(weights_cfg["travel_penalty_per_km"]) * frame["start_distance_km"].to_numpy()
        )
        score_matrix[engine] = score
        need_matrix[engine] = need
        reach_matrix[engine] = reach
        urgency_matrix[engine] = urgency
        prior_matrix[engine] = priors
        signal_mix_matrix[engine] = signal_mix

    engines = [
        key for key in ENGINE_LABELS if _opportunity_family(key) in set(config["opportunity_types"])
    ]
    if not engines:
        raise EngineError("opportunity_types does not enable any scoring engine")
    scores = np.column_stack([score_matrix[key] for key in engines])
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
    work["opportunity_type"] = work["recommended_engine"].map(ENGINE_LABELS)
    work["priority_score"] = best
    work["p_need"] = np.choose(best_index, [need_matrix[key] for key in engines])
    work["p_reach"] = np.choose(best_index, [reach_matrix[key] for key in engines])
    work["urgency_multiplier"] = np.choose(best_index, [urgency_matrix[key] for key in engines])
    work["mandate_value_index"] = values
    work["adapted_prior"] = np.choose(best_index, [prior_matrix[key] for key in engines])
    work["signal_mix"] = np.choose(best_index, [signal_mix_matrix[key] for key in engines])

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
    for cluster, group in work.groupby("territory_cluster", sort=True):
        top = group.nlargest(min(n, len(group)), "priority_score")
        centroid_lat = float(top["lat"].mean())
        centroid_lon = float(top["lon"].mean())
        start_distance = float(haversine_km(start["lat"], start["lon"], centroid_lat, centroid_lon))
        utility = float(top["priority_score"].sum()) - float(
            config["geography"]["cluster_start_penalty_per_km"]
        ) * start_distance
        eligible = len(group) >= n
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
    selected = (
        work[work["territory_cluster"] == best_cluster]
        .nlargest(n, "priority_score")
        .copy()
        .reset_index(drop=True)
    )
    return selected, {
        "number_of_clusters": n_clusters,
        "chosen_cluster": best_cluster,
        "chosen_cluster_utility": round(best_utility, 6),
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
        reason = (
            f"{ENGINE_LABELS[engine]} is the highest-scoring engine. The strongest positive inputs are {top_signals}. "
            f"Objective terms: P(need)={row['p_need']:.2f}, P(reach)={row['p_reach']:.2f}, "
            f"mandate-value index={row['mandate_value_index']:.2f}, urgency={row['urgency_multiplier']:.2f}; "
            f"travel penalty reflects {row['start_distance_km']:.1f} km from the start."
        )
        signals = (
            f"MEASURED: {int(row['local_business_count'])} named commercial neighbours within "
            f"{config['geography']['density_radius_km']:.1f} km. MEASURED PROXY: nearest mapped major-road "
            f"centre is {row['road_distance_km']:.2f} km; nearest anchor is {row['anchor_distance_km']:.2f} km. "
            f"INFERRED: category×engine need prior={row['adapted_prior']:.2f}. PROXY: same-category saturation="
            f"{row['competitive_saturation_proxy']:.2f}. UNRELIABLE CHANGE PROXY: OSM element-edit recency="
            f"{row['recent_edit_proxy']:.2f}; an OSM edit is not evidence of a business event."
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
                "data-source references": f"OSM {row['source_url']} | snapshot sha256:{snapshot_hash}",
                "recommended timing": config["sales_playbook"]["timing"][row["category"]],
                "conversation angle": play["conversation_angle"],
                "field instruction": play["field_instruction"],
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
    routed: pd.DataFrame, representative_output: pd.DataFrame, config: dict[str, Any], path: Path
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
            f"<a href='{html.escape(str(row['source_url']))}'>Open OSM source record</a></div>"
        )
        folium.Marker(
            [float(row["lat"]), float(row["lon"])],
            icon=folium.DivIcon(html=marker_html, icon_size=(32, 32), icon_anchor=(16, 16)),
            tooltip=f"{number}. {row['name']} — {ENGINE_LABELS[row['recommended_engine']]}",
            popup=folium.Popup(popup, max_width=380),
        ).add_to(fmap)
    folium.PolyLine(route_points, color="#0f2942", weight=4, opacity=0.82, dash_array="8 6").add_to(fmap)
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


def execute_engine(config_path: str | Path = "config.yaml", write_outputs: bool = True) -> RunResult:
    config_path = Path(config_path)
    config = load_config(config_path)
    snapshot_hash = sha256_file(config["snapshot_path"])
    all_candidates, degraded = load_and_engineer(config)
    feedback = read_feedback(config["feedback_path"])
    feedback_path = Path(config["feedback_path"])
    roads_path = Path(config["roads_path"])
    filtered, counts = apply_pre_score_filters(all_candidates, config, feedback)
    adjustments = feedback_prior_adjustments(config, feedback)
    scored = score_candidates(filtered, config, adjustments)
    engine_winner_counts = {
        str(key): int(value) for key, value in scored["recommended_engine"].value_counts().sort_index().items()
    }
    scored, counts = apply_post_score_filters(scored, config, counts)
    territory, cluster_manifest = select_daily_territory(scored, config)
    counts["chosen_territory_cluster"] = int(len(territory))
    routed, route_manifest = optimize_route(territory, config)
    representative_output = build_representative_output(routed, config, snapshot_hash)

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
        "roads_sha256": sha256_file(roads_path) if roads_path.exists() else None,
        "roads_path": str(roads_path),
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
    }
    output_dir = Path("outputs") / str(config["date"])
    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        representative_output.to_csv(output_dir / "daily_list.csv", index=False, lineterminator="\n")
        write_offline_map(routed, representative_output, config, output_dir / "daily_map.html")
        (output_dir / "run_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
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
        ]
        routed[internal_columns].to_csv(output_dir / "audit_candidates.csv", index=False, lineterminator="\n")
    return RunResult(representative_output, routed, manifest, output_dir)
