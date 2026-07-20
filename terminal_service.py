#!/usr/bin/env python3
"""Pure data/service layer for the local v6 CRE Terminal.

The module has no HTTP or browser dependency.  It keeps the complete candidate
universe in memory, applies server-authoritative filters, and returns only JSON-
serializable business data.  State-changing field workflows live in
``terminal_events.py`` and are added to the service through a narrow adapter.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd
import yaml

from engine import EngineError, load_config


FAMILIES = ("fit", "intent", "reachability", "timing", "mandate_value", "cost")
FILTER_COLUMNS = {
    "deal_type": "recommended_engine",
    "category": "category",
    "confidence": "confidence_band",
    "verification_grade": "verification_grade",
    "municipality": "municipality",
    "bant_stage": "bant_stage",
}
SORT_COLUMNS = {
    "rank",
    "name",
    "municipality",
    "category",
    "recommended_engine",
    "priority_score",
    "confidence_score",
    "verification_grade",
    "bant_score",
    "p_close",
    "expected_value_cad",
}


def _resolve_path(config_path: Path, value: str | Path) -> str:
    path = Path(value)
    return str(path if path.is_absolute() else (config_path.parent / path).resolve())


def load_terminal_config(path: str | Path) -> dict[str, Any]:
    """Load and validate the independent Terminal configuration."""

    config_path = Path(path).resolve()
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise EngineError(f"could not load Terminal config {config_path}: {exc}") from exc
    if not isinstance(config, dict):
        raise EngineError("Terminal config must contain a YAML mapping")
    required = {
        "candidates_path",
        "events_path",
        "notes_path",
        "p_close",
        "mandate_value_cad",
        "verification_grades",
        "pagination",
        "map",
    }
    missing = sorted(required.difference(config))
    if missing:
        raise EngineError(f"Terminal config is missing required keys: {missing}")
    for key in ("candidates_path", "events_path", "notes_path"):
        config[key] = _resolve_path(config_path, config[key])
    if config.get("engine_config_path"):
        config["engine_config_path"] = _resolve_path(config_path, config["engine_config_path"])

    probability = config["p_close"]
    if not isinstance(probability, dict) or probability.get("stage_label") != "HEURISTIC":
        raise EngineError("v1 p_close.stage_label must be HEURISTIC")
    features = probability.get("features")
    if not isinstance(features, dict) or not features:
        raise EngineError("p_close.features must be a non-empty mapping")
    for feature, controls in features.items():
        if not isinstance(controls, dict) or set(controls) != {"weight", "minimum", "maximum"}:
            raise EngineError(
                f"p_close feature {feature!r} must define weight, minimum, and maximum"
            )
        if float(controls["maximum"]) <= float(controls["minimum"]):
            raise EngineError(f"p_close feature {feature!r} maximum must exceed minimum")
    if int(probability.get("calibration_minimum_real_outcomes", 0)) < 200:
        raise EngineError("calibration_minimum_real_outcomes cannot be below 200")
    if int(config["pagination"].get("default_page_size", 0)) < 1:
        raise EngineError("pagination.default_page_size must be positive")
    if int(config["pagination"].get("maximum_page_size", 0)) < int(
        config["pagination"]["default_page_size"]
    ):
        raise EngineError("maximum_page_size must be at least default_page_size")
    grades = config["verification_grades"]
    if set(grades) != {"A", "B", "C"}:
        raise EngineError("verification_grades must define exactly A, B, and C")
    if not (float(grades["A"]) > float(grades["B"]) > float(grades["C"]) >= 0):
        raise EngineError("verification grade thresholds must descend A > B > C >= 0")
    if not isinstance(config["mandate_value_cad"], dict) or not config["mandate_value_cad"]:
        raise EngineError("mandate_value_cad must be a non-empty mapping")
    return config


def _feature_value(row: Mapping[str, Any], feature: str, bant_score: float) -> float:
    if feature == "phone_present":
        return float(bool(str(row.get("phone", "")).strip()))
    if feature == "website_present":
        return float(bool(str(row.get("website", "")).strip()))
    if feature == "bant_score":
        return float(bant_score)
    value = row.get(feature, 0.0)
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if not math.isfinite(numeric) else numeric


def heuristic_close_probability(
    row: Mapping[str, Any], config: Mapping[str, Any], bant_score: float = 0.0
) -> dict[str, Any]:
    """Return the configured v1 ranking heuristic and an explicit stage label."""

    controls = config["p_close"]
    logit = float(controls["intercept"])
    contributions: dict[str, float] = {}
    for feature, settings in controls["features"].items():
        minimum = float(settings["minimum"])
        maximum = float(settings["maximum"])
        raw = _feature_value(row, feature, bant_score)
        normalized = min(1.0, max(0.0, (raw - minimum) / (maximum - minimum)))
        contribution = normalized * float(settings["weight"])
        logit += contribution
        contributions[feature] = round(contribution, 8)
    probability = 1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, logit))))
    return {
        "p_close": round(probability, 8),
        "stage_label": str(controls["stage_label"]),
        "method": "CONFIGURED_LOGISTIC_RANKING_HEURISTIC",
        "feature_contributions": contributions,
    }


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if pd.isna(value):
        return None
    if isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _record(series: pd.Series, columns: list[str]) -> dict[str, Any]:
    return {column: _json_value(series.get(column)) for column in columns}


class TerminalService:
    """In-memory candidate query and dossier service."""

    def __init__(self, config_path: str | Path):
        self.config_path = Path(config_path).resolve()
        self.config = load_terminal_config(self.config_path)
        candidates_path = Path(self.config["candidates_path"])
        if not candidates_path.is_file():
            raise EngineError(f"Terminal candidates file does not exist: {candidates_path}")
        frame = pd.read_csv(candidates_path, keep_default_na=False, low_memory=False)
        required = {
            "osm_id",
            "name",
            "full_address",
            "municipality",
            "category",
            "recommended_engine",
            "priority_score",
            "confidence_score",
            "lat",
            "lon",
        }
        missing = sorted(required.difference(frame.columns))
        if missing:
            raise EngineError(f"Terminal candidates file is missing columns: {missing}")
        if frame.empty or frame["osm_id"].astype(str).duplicated().any():
            raise EngineError("Terminal candidate IDs must be non-empty and unique")
        frame["_source_order"] = np.arange(len(frame), dtype=int)
        for column in (
            "priority_score",
            "confidence_score",
            "lease_expiry_score",
            "lat",
            "lon",
        ):
            if column not in frame:
                frame[column] = 0.0
            frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)
        frame["bant_score"] = 0
        frame["bant_stage"] = "not_started"
        frame["p_close"] = frame.apply(
            lambda row: heuristic_close_probability(row, self.config, 0)["p_close"], axis=1
        )
        frame["p_close_label"] = str(self.config["p_close"]["stage_label"])
        mandate_values = {
            str(key): float(value) for key, value in self.config["mandate_value_cad"].items()
        }
        missing_engines = sorted(set(frame["recommended_engine"].astype(str)).difference(mandate_values))
        if missing_engines:
            raise EngineError(f"mandate_value_cad is missing engines: {missing_engines}")
        frame["mandate_value_cad"] = frame["recommended_engine"].astype(str).map(mandate_values)
        frame["expected_value_cad"] = (frame["p_close"] * frame["mandate_value_cad"]).round(2)
        thresholds = self.config["verification_grades"]
        frame["verification_grade"] = np.select(
            [
                frame["confidence_score"] >= float(thresholds["A"]),
                frame["confidence_score"] >= float(thresholds["B"]),
            ],
            ["A", "B"],
            default="C",
        )
        self.candidates = frame
        self._by_id = {str(value): index for index, value in frame["osm_id"].items()}
        self.event_store = None
        if self.config.get("engine_config_path"):
            required_event_sections = {"field", "funnel", "representative"}
            missing_sections = sorted(required_event_sections.difference(self.config))
            if missing_sections:
                raise EngineError(
                    f"event-enabled Terminal config is missing sections: {missing_sections}"
                )
            from terminal_events import TerminalEventStore

            self.event_store = TerminalEventStore(
                self.config,
                self.candidates,
                load_config(self.config["engine_config_path"]),
            )

    def _refresh_event_state(self) -> None:
        if self.event_store is None:
            return
        frame = self.candidates
        frame["bant_score"] = 0
        frame["bant_stage"] = "not_started"
        stage_rank = {
            "universe": 0,
            "callable": 1,
            "call_attempt": 2,
            "connected": 3,
            "qualified": 4,
            "visit": 5,
            "appointment": 6,
            "lead": 7,
            "mandate": 8,
        }
        stages = {
            str(row["osm_id"]): "callable" if str(row.get("phone", "")).strip() else "universe"
            for _, row in frame.iterrows()
        }
        for event in self.event_store.events():
            if bool(event.get("quarantined", False)):
                continue
            osm_id = str(event.get("osm_id", ""))
            if osm_id not in self._by_id:
                continue
            candidate_stage = str(event.get("funnel_stage", ""))
            if event.get("event_type") == "checkin":
                candidate_stage = "visit"
            if candidate_stage in stage_rank and stage_rank[candidate_stage] > stage_rank[stages[osm_id]]:
                stages[osm_id] = candidate_stage
            if event.get("bant") is not None:
                index = self._by_id[osm_id]
                frame.at[index, "bant_score"] = int(event.get("bant_score", 0))
                frame.at[index, "bant_stage"] = str(
                    event.get("qualification_tier", "not_started")
                )
        frame["funnel_stage"] = frame["osm_id"].astype(str).map(stages)
        changed = frame["bant_score"].astype(int).gt(0)
        for index in frame.index[changed]:
            close = heuristic_close_probability(
                frame.loc[index], self.config, float(frame.at[index, "bant_score"])
            )
            frame.at[index, "p_close"] = close["p_close"]
            frame.at[index, "expected_value_cad"] = round(
                close["p_close"] * float(frame.at[index, "mandate_value_cad"]), 2
            )
        self.event_store.candidates["p_close"] = self.event_store.candidates["osm_id"].astype(str).map(
            frame.set_index("osm_id")["p_close"]
        )

    def call_list(self, as_of_date: str) -> list[dict[str, Any]]:
        if self.event_store is None:
            raise EngineError("Terminal event store is not configured")
        self._refresh_event_state()
        return self.event_store.call_list(as_of_date)

    def query_candidates(
        self,
        page: int = 1,
        per_page: int | None = None,
        filters: Mapping[str, Any] | None = None,
        sort_by: str = "p_close",
        sort_direction: str = "desc",
    ) -> dict[str, Any]:
        self._refresh_event_state()
        if page < 1:
            raise ValueError("page must be at least 1")
        default_size = int(self.config["pagination"]["default_page_size"])
        maximum_size = int(self.config["pagination"]["maximum_page_size"])
        size = default_size if per_page is None else int(per_page)
        if size < 1 or size > maximum_size:
            raise ValueError(f"per_page must be between 1 and {maximum_size}")
        if sort_by not in SORT_COLUMNS:
            raise ValueError(f"unsupported sort column: {sort_by}")
        if sort_direction not in {"asc", "desc"}:
            raise ValueError("sort_direction must be asc or desc")
        work = self.candidates
        for key, value in (filters or {}).items():
            if value in (None, ""):
                continue
            if key in FILTER_COLUMNS:
                column = FILTER_COLUMNS[key]
                wanted = str(value).strip().casefold()
                if key == "deal_type" and wanted == "leasing":
                    work = work[work[column].astype(str).str.casefold().str.startswith("leasing_")]
                else:
                    work = work[work[column].astype(str).str.casefold().eq(wanted)]
            elif key == "has_phone":
                present = work["phone"].astype(str).str.strip().ne("")
                work = work[present if bool(value) else ~present]
            elif key == "search":
                query = str(value).strip()
                if query:
                    mask = (
                        work["name"].astype(str).str.contains(query, case=False, regex=False)
                        | work["full_address"].astype(str).str.contains(query, case=False, regex=False)
                    )
                    work = work[mask]
            else:
                raise ValueError(f"unsupported filter: {key}")
        ascending = sort_direction == "asc"
        work = work.sort_values([sort_by, "_source_order"], ascending=[ascending, True], kind="mergesort")
        filtered_total = int(len(work))
        start = (page - 1) * size
        page_frame = work.iloc[start : start + size]
        columns = [
            "rank",
            "osm_id",
            "name",
            "full_address",
            "municipality",
            "category",
            "recommended_engine",
            "priority_score",
            "confidence_score",
            "confidence_band",
            "verification_grade",
            "bant_score",
            "bant_stage",
            "phone",
            "website",
            "p_close",
            "p_close_label",
            "mandate_value_cad",
            "expected_value_cad",
            "lease_expiry_date",
        ]
        return {
            "universe_total": int(len(self.candidates)),
            "filtered_total": filtered_total,
            "page": page,
            "per_page": size,
            "pages": math.ceil(filtered_total / size) if filtered_total else 0,
            "records": [_record(row, columns) for _, row in page_frame.iterrows()],
        }

    def _candidate(self, osm_id: str) -> pd.Series:
        try:
            return self.candidates.loc[self._by_id[str(osm_id)]]
        except KeyError as exc:
            raise KeyError(f"unknown business ID: {osm_id}") from exc

    def get_dossier(self, osm_id: str) -> dict[str, Any]:
        self._refresh_event_state()
        row = self._candidate(osm_id)
        contributions: dict[str, dict[str, float]] = {}
        for family in FAMILIES:
            raw_column, contribution_column = f"family_{family}", f"contribution_{family}"
            if raw_column not in row.index or contribution_column not in row.index:
                raise EngineError(
                    f"Terminal evidence export lacks exact {family} family values for {osm_id}"
                )
            contributions[family] = {
                "raw": round(float(row[raw_column]), 8),
                "points": round(float(row[contribution_column]), 8),
            }
        ordered = sorted(
            ((family, values["points"]) for family, values in contributions.items() if family != "cost"),
            key=lambda item: (-item[1], item[0]),
        )
        expiry = str(row.get("lease_expiry_date", "")).strip()
        why_parts = [
            f"{ordered[0][0]} is the strongest configured contribution at {ordered[0][1]:+.2f} points"
        ]
        if expiry:
            why_parts.append(f"lease expiry is recorded for {expiry}")
        else:
            why_parts.append("lease expiry is not captured and must be confirmed")
        if bool(row.get("market_change_flag", False)):
            why_parts.append("a nearby measured municipal market-change flag is active")
        chain = bool(row.get("chain_flag", False))
        probable_bant = {
            "authority": {
                "status": "PROBABLE_SIGNAL",
                "value": "corporate-contact playbook" if chain else "on-site decision-maker may be reachable",
                "instruction": "Confirm role; do not record an individual's name.",
            },
            "need": {
                "status": "PROBABLE_SIGNAL" if bool(row.get("municipal_match", False)) else "UNKNOWN",
                "value": "nearby municipal activity warrants a CRE-need question"
                if bool(row.get("municipal_match", False))
                else "no direct need evidence",
                "instruction": "Confirm space type, approximate size, and reason.",
            },
            "timeline": {
                "status": "FIELD_OBSERVED" if expiry else "UNKNOWN",
                "value": expiry or "not captured",
                "instruction": "Confirm expiry or decision window.",
            },
            "budget": {
                "status": "UNKNOWN",
                "value": "not inferred",
                "instruction": "Capture only after a decision-maker conversation.",
            },
        }
        close = heuristic_close_probability(row, self.config, float(row["bant_score"]))
        engine = str(row["recommended_engine"])
        evidence_columns = [
            "source_url",
            "municipal_source_url",
            "municipal_record_id",
            "municipal_match_type",
            "municipal_event_date",
        ]
        history: list[dict[str, Any]] = []
        notes: list[dict[str, Any]] = []
        if self.event_store is not None:
            history = sorted(
                [
                    event
                    for event in self.event_store.events()
                    if str(event.get("osm_id", "")) == str(osm_id)
                ],
                key=lambda event: (str(event.get("recorded_at", "")), str(event.get("event_id", ""))),
                reverse=True,
            )
            notes = self.event_store.note_history(osm_id=str(osm_id))
        contact_windows = self.config.get("category_contact_windows", {})
        return {
            "osm_id": str(row["osm_id"]),
            "business": str(row["name"]),
            "address": str(row["full_address"]),
            "municipality": str(row["municipality"]),
            "category": str(row["category"]),
            "deal_type": engine,
            "priority_score": round(float(row["priority_score"]), 8),
            "confidence_score": round(float(row["confidence_score"]), 8),
            "verification_grade": str(row["verification_grade"]),
            "p_close": close["p_close"],
            "p_close_label": close["stage_label"],
            "p_close_method": close["method"],
            "expected_value_cad": round(
                close["p_close"] * float(self.config["mandate_value_cad"][engine]), 2
            ),
            "score_contributions": contributions,
            "expiry_timeline": {
                "date": expiry or None,
                "status": "FIELD_OBSERVED" if expiry else "INCOMPLETE",
                "score": round(float(row.get("lease_expiry_score", 0.0)), 8),
            },
            "vacancy_context": {
                "status": str(row.get("vacancy_context_status", "UNAVAILABLE_NEUTRAL")),
                "score": round(float(row.get("vacancy_context_score", 0.5)), 8),
                "measurement_label": "NOT_A_MEASUREMENT",
            },
            "why_today": "; ".join(why_parts) + ".",
            "intel": {
                "probable_bant": probable_bant,
                "contact_window": contact_windows.get(str(row["category"])),
                "chain_playbook": "corporate" if chain else "independent/on-site",
            },
            "evidence": {column: _json_value(row.get(column, "")) for column in evidence_columns},
            "visit_history": history,
            "notes": notes,
            "market_context": {
                "change_flag": bool(row.get("market_change_flag", False)),
                "change_score": round(float(row.get("market_change_score", 0.0)), 8),
            },
        }

    def map_points(
        self, bounds: tuple[float, float, float, float], limit: int | None = None
    ) -> dict[str, Any]:
        self._refresh_event_state()
        south, west, north, east = (float(value) for value in bounds)
        if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
            raise ValueError("invalid map bounds")
        maximum = int(self.config["map"]["maximum_points"])
        size = maximum if limit is None else int(limit)
        if size < 1 or size > maximum:
            raise ValueError(f"map limit must be between 1 and {maximum}")
        work = self.candidates[
            self.candidates["lat"].between(south, north)
            & self.candidates["lon"].between(west, east)
        ].sort_values(["p_close", "_source_order"], ascending=[False, True], kind="mergesort")
        columns = [
            "osm_id",
            "name",
            "lat",
            "lon",
            "municipality",
            "recommended_engine",
            "p_close",
            "p_close_label",
            "expected_value_cad",
            "lease_expiry_date",
            "vacancy_context_status",
            "market_change_flag",
            "IN_ROUTE",
        ]
        points = [_record(row, columns) for _, row in work.head(size).iterrows()]
        return {
            "matching_points": int(len(work)),
            "returned_points": len(points),
            "truncated": len(work) > size,
            "points": points,
        }
