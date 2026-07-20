#!/usr/bin/env python3
"""Pure data/service layer for the local v6 CRE Terminal.

The module has no HTTP or browser dependency.  It keeps the complete candidate
universe in memory, applies server-authoritative filters, and returns only JSON-
serializable business data.  State-changing field workflows live in
``terminal_events.py`` and are added to the service through a narrow adapter.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd
import yaml

from engine import EngineError, load_config
from config_protocol import load_yaml_unique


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
TERMINAL_ROOT_KEYS = {
    "candidates_path", "events_path", "notes_path", "engine_config_path",
    "representative", "field", "funnel", "category_contact_windows", "p_close",
    "mandate_value_cad", "verification_grades", "pagination", "map", "sheets", "admin",
    "observability",
}


def _resolve_path(config_path: Path, value: str | Path) -> str:
    path = Path(value)
    return str(path if path.is_absolute() else (config_path.parent / path).resolve())


def load_terminal_config(path: str | Path) -> dict[str, Any]:
    """Load and validate the independent Terminal configuration."""

    config_path = Path(path).resolve()
    try:
        config = load_yaml_unique(config_path)
    except (OSError, yaml.YAMLError) as exc:
        raise EngineError(f"could not load Terminal config {config_path}: {exc}") from exc
    if not isinstance(config, dict):
        raise EngineError("Terminal config must contain a YAML mapping")
    unknown = sorted(set(config).difference(TERMINAL_ROOT_KEYS))
    if unknown:
        raise EngineError(f"unknown top-level Terminal config keys: {unknown}")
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
    map_settings = config["map"]
    if not isinstance(map_settings, dict) or int(map_settings.get("maximum_points", 0)) < 1:
        raise EngineError("map.maximum_points must be positive")
    if "maximum_clusters" in map_settings and not 10 <= int(map_settings["maximum_clusters"]) <= 5000:
        raise EngineError("map.maximum_clusters must be between 10 and 5000")
    if "field" in config:
        field = config["field"]
        for key in ("checkin_outcomes", "note_tags"):
            values = list(field.get(key, []))
            if not values or len(values) != len(set(str(value) for value in values)):
                raise EngineError(f"field.{key} must be a non-empty unique list")
        if float(field.get("checkin_max_distance_m", 0)) <= 0 or float(
            field.get("note_auto_link_m", 0)
        ) <= 0:
            raise EngineError("field distance thresholds must be positive")
    if "funnel" in config:
        funnel = config["funnel"]
        outcomes = list(funnel.get("call_outcomes", []))
        if not outcomes or len(outcomes) != len(set(str(value) for value in outcomes)):
            raise EngineError("funnel.call_outcomes must be a non-empty unique list")
        thresholds = funnel.get("bant_thresholds", {})
        develop = int(thresholds.get("develop_minimum", 0))
        pursue = int(thresholds.get("pursue_minimum", 0))
        if not 1 <= develop < pursue <= 12:
            raise EngineError("BANT thresholds must satisfy 1 <= develop < pursue <= 12")
    if "admin" in config:
        editable = list(config["admin"].get("editable_paths", []))
        if len(editable) != len(set(str(value) for value in editable)):
            raise EngineError("admin.editable_paths must be unique")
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


def _vectorized_close_probabilities(
    frame: pd.DataFrame,
    config: Mapping[str, Any],
    bant_scores: float | np.ndarray | pd.Series = 0.0,
) -> np.ndarray:
    """Evaluate the exact scalar heuristic contract without row-wise Python work."""

    controls = config["p_close"]
    size = len(frame)
    if np.isscalar(bant_scores):
        bant = np.full(size, float(bant_scores), dtype=float)
    else:
        bant = np.asarray(bant_scores, dtype=float)
        if bant.shape != (size,):
            raise ValueError("bant_scores must contain exactly one value per candidate")
    logit = np.full(size, float(controls["intercept"]), dtype=float)
    for feature, settings in controls["features"].items():
        if feature == "phone_present":
            raw = frame.get("phone", pd.Series("", index=frame.index)).astype(str).str.strip().ne("").to_numpy(dtype=float)
        elif feature == "website_present":
            raw = frame.get("website", pd.Series("", index=frame.index)).astype(str).str.strip().ne("").to_numpy(dtype=float)
        elif feature == "bant_score":
            raw = bant
        elif feature in frame:
            raw = pd.to_numeric(frame[feature], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        else:
            raw = np.zeros(size, dtype=float)
        raw = np.nan_to_num(raw, nan=0.0, posinf=0.0, neginf=0.0)
        minimum = float(settings["minimum"])
        maximum = float(settings["maximum"])
        normalized = np.clip((raw - minimum) / (maximum - minimum), 0.0, 1.0)
        logit += normalized * float(settings["weight"])
    probability = 1.0 / (1.0 + np.exp(-np.clip(logit, -35.0, 35.0)))
    return np.round(probability, 8)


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


def _nested_value(payload: Mapping[str, Any], dotted_path: str) -> Any:
    value: Any = payload
    for part in dotted_path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            raise KeyError(dotted_path)
        value = value[part]
    return value


def _set_nested_value(payload: dict[str, Any], dotted_path: str, value: Any) -> None:
    parts = dotted_path.split(".")
    target = payload
    for part in parts[:-1]:
        child = target.get(part)
        if not isinstance(child, dict):
            raise KeyError(dotted_path)
        target = child
    if parts[-1] not in target:
        raise KeyError(dotted_path)
    target[parts[-1]] = value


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
        frame["p_close"] = _vectorized_close_probabilities(frame, self.config)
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
        self.facets = {
            key: sorted(
                value
                for value in frame[column].astype(str).str.strip().unique().tolist()
                if value
            )
            for key, column in FILTER_COLUMNS.items()
            if column in frame
        }
        self._by_id = {str(value): index for index, value in frame["osm_id"].items()}
        self._base_p_close = frame["p_close"].to_numpy(copy=True)
        self._base_funnel_stage = np.where(
            frame.get("phone", pd.Series("", index=frame.index)).astype(str).str.strip().ne(""),
            "callable",
            "universe",
        )
        self._event_state_signature: tuple[bool, int, int] | None = None
        self._engine_job_lock = threading.Lock()
        self._engine_job: dict[str, Any] = {
            "status": "IDLE",
            "started_at": None,
            "finished_at": None,
            "returncode": None,
            "stdout_tail": "",
            "stderr_tail": "",
        }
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
        events_path = Path(self.event_store.events_path)
        if events_path.exists():
            stat = events_path.stat()
            signature = (True, int(stat.st_mtime_ns), int(stat.st_size))
        else:
            signature = (False, 0, 0)
        if signature == self._event_state_signature:
            return
        frame = self.candidates
        stage_labels = (
            "universe",
            "callable",
            "call_attempt",
            "connected",
            "qualified",
            "visit",
            "appointment",
            "lead",
            "mandate",
        )
        stage_rank = {label: rank for rank, label in enumerate(stage_labels)}
        stage_codes = np.where(np.asarray(self._base_funnel_stage) == "callable", 1, 0)
        bant_scores = np.zeros(len(frame), dtype=int)
        bant_stages = np.full(len(frame), "not_started", dtype=object)
        for event in self.event_store.events():
            quarantined = str(event.get("quarantined", False)).strip().casefold() in {
                "true",
                "1",
                "yes",
            }
            if quarantined:
                continue
            osm_id = str(event.get("osm_id", ""))
            if osm_id not in self._by_id:
                continue
            index = self._by_id[osm_id]
            position = int(frame.index.get_loc(index))
            candidate_stage = str(event.get("funnel_stage", ""))
            if event.get("event_type") == "checkin":
                candidate_stage = "visit"
            if candidate_stage in stage_rank:
                stage_codes[position] = max(stage_codes[position], stage_rank[candidate_stage])
            if event.get("bant") is not None:
                bant_scores[position] = int(event.get("bant_score", 0))
                bant_stages[position] = str(event.get("qualification_tier", "not_started"))
        frame["bant_score"] = bant_scores
        frame["bant_stage"] = bant_stages
        frame["funnel_stage"] = np.asarray(stage_labels, dtype=object)[stage_codes]
        frame["p_close"] = self._base_p_close
        changed = bant_scores > 0
        if changed.any():
            frame.loc[changed, "p_close"] = _vectorized_close_probabilities(
                frame.loc[changed], self.config, bant_scores[changed]
            )
        frame["expected_value_cad"] = (
            frame["p_close"] * frame["mandate_value_cad"]
        ).round(2)
        p_close_by_id = pd.Series(
            frame["p_close"].to_numpy(), index=frame["osm_id"].astype(str)
        )
        self.event_store.candidates["p_close"] = self.event_store.candidates["osm_id"].astype(str).map(
            p_close_by_id
        )
        self._event_state_signature = signature

    def call_list(self, as_of_date: str) -> list[dict[str, Any]]:
        if self.event_store is None:
            raise EngineError("Terminal event store is not configured")
        self._refresh_event_state()
        return self.event_store.call_list(as_of_date)

    def config_view(self) -> dict[str, Any]:
        admin = self.config.get("admin", {})
        editable = [str(path) for path in admin.get("editable_paths", [])]
        values: dict[str, Any] = {}
        for path in editable:
            try:
                values[path] = _nested_value(self.config, path)
            except KeyError as exc:
                raise EngineError(f"admin editable path does not exist: {path}") from exc
        return {"editable_paths": editable, "values": values}

    def update_config(self, changes: Mapping[str, Any]) -> dict[str, Any]:
        if not changes:
            raise ValueError("at least one config change is required")
        editable = set(self.config_view()["editable_paths"])
        unknown = sorted(set(changes).difference(editable))
        if unknown:
            raise ValueError(f"config path is not editable: {unknown}")
        try:
            raw = load_yaml_unique(self.config_path)
        except (OSError, yaml.YAMLError) as exc:
            raise EngineError(f"could not reopen Terminal config: {exc}") from exc
        if not isinstance(raw, dict):
            raise EngineError("Terminal config must contain a YAML mapping")
        for path, value in changes.items():
            try:
                current = _nested_value(raw, path)
                if isinstance(current, bool):
                    if not isinstance(value, bool):
                        raise ValueError(f"{path} must be boolean")
                elif isinstance(current, int) and not isinstance(current, bool):
                    if not isinstance(value, int) or isinstance(value, bool):
                        raise ValueError(f"{path} must be an integer")
                elif isinstance(current, float):
                    if not isinstance(value, (int, float)) or isinstance(value, bool):
                        raise ValueError(f"{path} must be numeric")
                    value = float(value)
                elif isinstance(current, str) and not isinstance(value, str):
                    raise ValueError(f"{path} must be text")
                _set_nested_value(raw, path, value)
            except KeyError as exc:
                raise ValueError(f"unknown config path: {path}") from exc
        temporary = self.config_path.with_suffix(self.config_path.suffix + ".tmp")
        temporary.write_text(
            yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        try:
            load_terminal_config(temporary)
            os.replace(temporary, self.config_path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        self.__init__(self.config_path)
        return {"updated": sorted(changes), "restart_required": False}

    def admin_status(self) -> dict[str, Any]:
        admin = self.config.get("admin", {})
        raw_health_path = str(admin.get("run_health_path", "")).strip()
        if raw_health_path:
            health_path = Path(raw_health_path)
            if not health_path.is_absolute():
                health_path = (self.config_path.parent / health_path).resolve()
        else:
            health_path = Path("")
        if raw_health_path and health_path.is_file():
            try:
                run_health = json.loads(health_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                run_health = {
                    "status": "INVALID_RUN_HEALTH",
                    "detail": f"{type(exc).__name__}: {exc}",
                    "path": str(health_path),
                }
        else:
            run_health = {
                "status": "UNAVAILABLE_NO_RUN_HEALTH",
                "path": str(health_path) if raw_health_path else None,
            }
        sync = getattr(self.event_store, "sync", None) if self.event_store is not None else None
        if sync is None:
            sheets = {
                "status": "UNAVAILABLE_NOT_CONFIGURED",
                "queued": 0,
                "enabled": False,
            }
        else:
            sheets = {
                "status": "READY" if sync.enabled else "UNAVAILABLE_NOT_CONFIGURED",
                "queued": len(sync.pending()),
                "enabled": sync.enabled,
                "spreadsheet_configured": bool(sync.spreadsheet_id),
            }
        with self._engine_job_lock:
            engine_job = dict(self._engine_job)
        return {
            "run_health": run_health,
            "sheets": sheets,
            "config": self.config_view(),
            "universe_rows": int(len(self.candidates)),
            "engine_job": engine_job,
            "observability": self._observability_status(),
        }

    def _observability_status(self) -> dict[str, Any]:
        raw_path = str(self.config.get("observability", {}).get("log_path", "")).strip()
        if not raw_path:
            return {"status": "UNAVAILABLE_NOT_CONFIGURED", "requests": 0, "errors": 0}
        path = Path(raw_path)
        if not path.is_absolute():
            path = (self.config_path.parent / path).resolve()
        if not path.exists():
            return {"status": "READY_NO_REQUESTS", "path": str(path), "requests": 0, "errors": 0}
        requests_count = 0
        errors = 0
        latest: dict[str, Any] | None = None
        for line in path.read_text(encoding="utf-8").splitlines()[-1000:]:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                errors += 1
                continue
            if row.get("event") == "request":
                requests_count += 1
                if int(row.get("status", 0)) >= 400:
                    errors += 1
                latest = row
        return {
            "status": "ACTIVE",
            "path": str(path),
            "requests_last_1000": requests_count,
            "errors_last_1000": errors,
            "latest_request": latest,
        }

    def _default_engine_runner(self) -> dict[str, Any]:
        engine_config = str(self.config.get("engine_config_path", "")).strip()
        if not engine_config:
            raise EngineError("engine_config_path is required to run the engine")
        timeout = int(self.config.get("admin", {}).get("engine_timeout_seconds", 900))
        if not 30 <= timeout <= 3600:
            raise EngineError("admin.engine_timeout_seconds must be between 30 and 3600")
        completed = subprocess.run(
            [sys.executable, "run.py", "--config", engine_config],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "returncode": int(completed.returncode),
            "stdout_tail": completed.stdout[-4000:],
            "stderr_tail": completed.stderr[-4000:],
        }

    def start_engine_run(self) -> dict[str, Any]:
        """Start one bounded background run; duplicate clicks return the live job."""

        with self._engine_job_lock:
            if self._engine_job["status"] == "RUNNING":
                return dict(self._engine_job)
            self._engine_job = {
                "status": "RUNNING",
                "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "finished_at": None,
                "returncode": None,
                "stdout_tail": "",
                "stderr_tail": "",
            }

        def worker() -> None:
            try:
                runner = getattr(self, "_engine_runner", self._default_engine_runner)
                result = runner()
                returncode = int(result.get("returncode", 1))
                update = {
                    "status": "SUCCEEDED" if returncode == 0 else "FAILED",
                    "returncode": returncode,
                    "stdout_tail": str(result.get("stdout_tail", "")),
                    "stderr_tail": str(result.get("stderr_tail", "")),
                }
            except Exception as exc:
                update = {
                    "status": "FAILED",
                    "returncode": None,
                    "stdout_tail": "",
                    "stderr_tail": f"{type(exc).__name__}: {exc}",
                }
            update["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with self._engine_job_lock:
                self._engine_job.update(update)

        threading.Thread(target=worker, name="terminal-engine-run", daemon=True).start()
        with self._engine_job_lock:
            return dict(self._engine_job)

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
            "snapshot_age_days",
            "freshness_score",
        ]
        return {
            "universe_total": int(len(self.candidates)),
            "filtered_total": filtered_total,
            "page": page,
            "per_page": size,
            "pages": math.ceil(filtered_total / size) if filtered_total else 0,
            "facets": self.facets,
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
        suppression_reason = str(row.get("engine_suppression_reason", "")).strip()
        if suppression_reason:
            why_parts.append(
                "local Seller/Investor authority is suppressed for this chain operator; use the corporate-contact playbook"
            )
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
            "fetched_at",
            "source_timestamp",
            "source_reliability",
            "snapshot_age_days",
            "freshness_score",
            "municipal_source_url",
            "municipal_fetched_at",
            "municipal_source_modified_at",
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
                "engine_suppression_reason": suppression_reason or None,
            },
            "evidence": {column: _json_value(row.get(column, "")) for column in evidence_columns},
            "data_freshness": {
                "business_snapshot": "MEASURED_SNAPSHOT"
                if str(row.get("fetched_at", "")).strip()
                else "UNAVAILABLE_NOT_EXPORTED",
                "municipal_snapshot": "MEASURED_MATCH"
                if str(row.get("municipal_fetched_at", "")).strip()
                else "UNAVAILABLE_NO_MATCH_OR_TIMESTAMP",
                "snapshot_age_days": _json_value(row.get("snapshot_age_days", "")),
                "source_reliability": _json_value(row.get("source_reliability", "")),
                "freshness_score": _json_value(row.get("freshness_score", "")),
            },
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

    def map_view(
        self, bounds: tuple[float, float, float, float], zoom: int
    ) -> dict[str, Any]:
        """Represent every in-bounds candidate through bounded grid clusters."""

        self._refresh_event_state()
        south, west, north, east = (float(value) for value in bounds)
        if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
            raise ValueError("invalid map bounds")
        zoom_level = int(zoom)
        if not 1 <= zoom_level <= 22:
            raise ValueError("zoom must be between 1 and 22")
        configured_maximum = int(self.config["map"].get("maximum_clusters", 900))
        if not 10 <= configured_maximum <= 5000:
            raise EngineError("map.maximum_clusters must be between 10 and 5000")
        adaptive_maximum = min(
            configured_maximum, max(16, int(4 ** max(0, min(zoom_level - 5, 5))))
        )
        x_bins = max(1, int(math.ceil(math.sqrt(adaptive_maximum))))
        y_bins = max(1, int(adaptive_maximum // x_bins))
        work = self.candidates[
            self.candidates["lat"].between(south, north)
            & self.candidates["lon"].between(west, east)
        ].copy()
        if work.empty:
            return {
                "matching_points": 0,
                "represented_points": 0,
                "cluster_count": 0,
                "clusters": [],
                "route_points": [],
            }
        work["_grid_x"] = np.minimum(
            x_bins - 1,
            np.floor((work["lon"] - west) / (east - west) * x_bins).astype(int),
        )
        work["_grid_y"] = np.minimum(
            y_bins - 1,
            np.floor((work["lat"] - south) / (north - south) * y_bins).astype(int),
        )
        group_columns = ["_grid_y", "_grid_x"]
        leaders = (
            work.sort_values(
                ["p_close", "_source_order"], ascending=[False, True], kind="mergesort"
            )
            .drop_duplicates(group_columns)
            .set_index(group_columns)
        )
        route_flag = (
            work["IN_ROUTE"].astype(str).str.casefold().isin({"true", "1", "yes"})
            if "IN_ROUTE" in work
            else pd.Series(False, index=work.index)
        )
        work["_route_flag"] = route_flag
        work["_expiry_flag"] = work.get(
            "lease_expiry_date", pd.Series("", index=work.index)
        ).astype(str).str.strip().ne("")
        work["_market_flag"] = work.get(
            "market_change_flag", pd.Series(False, index=work.index)
        ).astype(str).str.casefold().isin({"true", "1", "yes"})
        aggregated = work.groupby(group_columns, sort=True).agg(
            lat=("lat", "mean"),
            lon=("lon", "mean"),
            count=("osm_id", "size"),
            max_p_close=("p_close", "max"),
            route=("_route_flag", "max"),
            expiry=("_expiry_flag", "max"),
            market_change=("_market_flag", "max"),
        )
        clusters: list[dict[str, Any]] = []
        for key, values in aggregated.iterrows():
            leader = leaders.loc[key]
            count = int(values["count"])
            clusters.append(
                {
                    "cluster_id": f"grid/{int(key[0])}/{int(key[1])}",
                    "lat": round(float(values["lat"]), 7),
                    "lon": round(float(values["lon"]), 7),
                    "count": count,
                    "max_p_close": round(float(values["max_p_close"]), 8),
                    "has_route": bool(values["route"]),
                    "has_expiry": bool(values["expiry"]),
                    "has_market_change": bool(values["market_change"]),
                    "leading_name": str(leader["name"]),
                    "leading_engine": str(leader["recommended_engine"]),
                    "osm_id": str(leader["osm_id"]) if count == 1 else None,
                }
            )
        route_columns = [
            "osm_id",
            "name",
            "lat",
            "lon",
            "route_position",
            "p_close",
        ]
        route_frame = work[work["_route_flag"]].sort_values(
            ["route_position", "_source_order"], kind="mergesort"
        )
        route_points = [_record(row, route_columns) for _, row in route_frame.iterrows()]
        return {
            "matching_points": int(len(work)),
            "represented_points": int(sum(cluster["count"] for cluster in clusters)),
            "cluster_count": len(clusters),
            "clusters": clusters,
            "route_points": route_points,
        }
