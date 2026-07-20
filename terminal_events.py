#!/usr/bin/env python3
"""Append-only field/call events and atomic free-pin notes for the Terminal."""

from __future__ import annotations

import json
import math
import os
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd

from engine import FEEDBACK_COLUMNS, EngineError
from feedback import append_feedback
from operations import distance_km
from terminal_sync import SheetsSyncQueue


def qualification_tier(score: int, settings: Mapping[str, Any]) -> str:
    thresholds = settings["funnel"]["bant_thresholds"]
    if score >= int(thresholds["pursue_minimum"]):
        return "pursue"
    if score >= int(thresholds["develop_minimum"]):
        return "develop"
    return "nurture"


def _iso_now(clock: Callable[[], datetime]) -> str:
    value = clock()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"{field} must use YYYY-MM-DD") from exc


def _as_bool(value: Any) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


class TerminalEventStore:
    """Validated event store that delegates learning rows to the existing guard."""

    def __init__(
        self,
        settings: Mapping[str, Any],
        candidates: pd.DataFrame,
        engine_config: Mapping[str, Any],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = dict(settings)
        self.events_path = Path(str(settings["events_path"]))
        self.notes_path = Path(str(settings["notes_path"]))
        self.engine_config = dict(engine_config)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        required = {
            "osm_id",
            "name",
            "full_address",
            "municipality",
            "category",
            "recommended_engine",
            "lat",
            "lon",
            "phone",
            "p_close",
        }
        missing = sorted(required.difference(candidates.columns))
        if missing:
            raise EngineError(f"event candidate contract is missing columns: {missing}")
        if candidates["osm_id"].astype(str).duplicated().any():
            raise EngineError("event candidate IDs must be unique")
        self.candidates = candidates.copy()
        self._by_id = {
            str(row["osm_id"]): row for _, row in self.candidates.iterrows()
        }
        self._call_list_cache_key: tuple[bool, int, int, str] | None = None
        self._call_list_cache: list[dict[str, Any]] = []
        field = settings.get("field", {})
        if float(field.get("checkin_max_distance_m", 0)) <= 0:
            raise EngineError("field.checkin_max_distance_m must be positive")
        if float(field.get("note_auto_link_m", 0)) <= 0:
            raise EngineError("field.note_auto_link_m must be positive")
        self.sync = SheetsSyncQueue(settings["sheets"]) if settings.get("sheets") else None

    def _candidate(self, osm_id: str) -> pd.Series:
        try:
            return self._by_id[str(osm_id)]
        except KeyError as exc:
            raise ValueError(f"unknown business ID: {osm_id}") from exc

    def events(self) -> list[dict[str, Any]]:
        if not self.events_path.exists():
            return []
        result: list[dict[str, Any]] = []
        for line_number, line in enumerate(
            self.events_path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise EngineError(
                    f"invalid Terminal event JSON on line {line_number}"
                ) from exc
            if not isinstance(value, dict):
                raise EngineError(f"Terminal event line {line_number} is not an object")
            result.append(value)
        return result

    def _append_event(self, event: dict[str, Any]) -> dict[str, Any]:
        if any(existing.get("event_id") == event["event_id"] for existing in self.events()):
            raise EngineError(f"duplicate Terminal event ID: {event['event_id']}")
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(event, sort_keys=True, ensure_ascii=False, allow_nan=False)
        with self.events_path.open("a", encoding="utf-8") as handle:
            handle.write(serialized + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        if self.sync is not None:
            tab_key = "notes" if event.get("event_type") == "location_note" else "events"
            self.sync.enqueue(self.sync.tabs[tab_key], event)
        return event

    def _feedback_record(
        self,
        candidate: pd.Series,
        representative: str,
        recorded_at: str,
        **values: Any,
    ) -> dict[str, str]:
        record = {
            "recorded_at": recorded_at,
            "run_date": str(self.engine_config["date"]),
            "representative": str(representative).strip(),
            "osm_id": str(candidate["osm_id"]),
            "business_name": str(candidate["name"]),
            "category": str(candidate["category"]),
            "recommended_engine": str(candidate["recommended_engine"]),
            "visited": "false",
            "decision_maker_reached": "false",
            "conversation_completed": "false",
            "interest_level": "none",
            "opportunity_type_discovered": "none",
            "follow_up_required": "false",
            "appointment_booked": "false",
            "lead_created": "false",
            "incorrect_recommendation": "false",
            "outcome": "",
            "follow_up_due": "",
            "lease_expiry_date": "",
            "checkin_lat": "",
            "checkin_lon": "",
            "checkin_at": "",
            "failure_reason": "",
            "notes": "",
            "manager_review": "not_required",
            "quarantined": "false",
            "anomaly_reason": "",
            "evidence_status": "FIELD_OBSERVED",
        }
        record.update({key: str(value) for key, value in values.items()})
        if not record["representative"]:
            raise ValueError("representative is required")
        return {column: record.get(column, "") for column in FEEDBACK_COLUMNS}

    def record_checkin(
        self,
        osm_id: str,
        representative: str,
        outcome: str,
        latitude: float | None = None,
        longitude: float | None = None,
        location_source: str = "gps",
    ) -> dict[str, Any]:
        candidate = self._candidate(osm_id)
        allowed = {str(value) for value in self.settings["field"]["checkin_outcomes"]}
        if outcome not in allowed:
            raise ValueError(f"check-in outcome must be one of {sorted(allowed)}")
        if location_source not in {"gps", "manual"}:
            raise ValueError("location_source must be gps or manual")
        if (latitude is None) != (longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if location_source == "gps" and latitude is None:
            raise ValueError("GPS check-in requires coordinates; use location_source=manual")
        distance_m: float | None = None
        anomalies: list[str] = []
        if latitude is not None and longitude is not None:
            if not (-90 <= float(latitude) <= 90 and -180 <= float(longitude) <= 180):
                raise ValueError("invalid check-in coordinates")
            distance_m = distance_km(
                float(candidate["lat"]),
                float(candidate["lon"]),
                float(latitude),
                float(longitude),
            ) * 1000.0
            maximum = float(self.settings["field"]["checkin_max_distance_m"])
            if distance_m > maximum:
                anomalies.append(f"checkin_distance_exceeds_{int(maximum)}m")
        recorded_at = _iso_now(self.clock)
        follow_up = outcome == "not_home"
        feedback = self._feedback_record(
            candidate,
            representative,
            recorded_at,
            visited="true",
            outcome=outcome,
            follow_up_required=str(follow_up).lower(),
            checkin_lat="" if latitude is None else str(float(latitude)),
            checkin_lon="" if longitude is None else str(float(longitude)),
            checkin_at=recorded_at,
            notes=f"Terminal auto check-in; location_source={location_source}",
        )
        guarded = append_feedback(self.engine_config, feedback, additional_anomalies=anomalies)
        event = {
            "schema_version": 2,
            "event_id": str(uuid.uuid4()),
            "event_type": "checkin",
            "recorded_at": recorded_at,
            "representative": str(representative),
            "osm_id": str(candidate["osm_id"]),
            "business_name": str(candidate["name"]),
            "address": str(candidate["full_address"]),
            "outcome": outcome,
            "latitude": None if latitude is None else float(latitude),
            "longitude": None if longitude is None else float(longitude),
            "location_source": location_source,
            "distance_to_business_m": None
            if distance_m is None
            else round(distance_m, 3),
            "quarantined": _as_bool(guarded["quarantined"]),
            "anomaly_reason": guarded["anomaly_reason"],
            "evidence_status": guarded["evidence_status"],
        }
        return self._append_event(event)

    def _load_notes(self) -> dict[str, Any]:
        if not self.notes_path.exists():
            return {"schema_version": 2, "notes": []}
        try:
            value = json.loads(self.notes_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise EngineError(f"invalid note store: {self.notes_path}") from exc
        if not isinstance(value, dict) or value.get("schema_version") != 2 or not isinstance(
            value.get("notes"), list
        ):
            raise EngineError("note store must use schema_version 2 and a notes list")
        return value

    def _write_notes(self, payload: dict[str, Any]) -> None:
        self.notes_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.notes_path.with_suffix(self.notes_path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.notes_path)

    def add_location_note(
        self,
        representative: str,
        latitude: float,
        longitude: float,
        tag: str,
        text: str,
    ) -> dict[str, Any]:
        if tag not in {str(value) for value in self.settings["field"]["note_tags"]}:
            raise ValueError("unrecognized location-note tag")
        note_text = str(text).strip()
        if not note_text or len(note_text) > 1000:
            raise ValueError("location note must contain 1 to 1000 characters")
        if not str(representative).strip():
            raise ValueError("representative is required")
        if not (-90 <= float(latitude) <= 90 and -180 <= float(longitude) <= 180):
            raise ValueError("invalid note coordinates")
        distances = self.candidates.apply(
            lambda row: distance_km(
                float(latitude), float(longitude), float(row["lat"]), float(row["lon"])
            )
            * 1000.0,
            axis=1,
        )
        nearest_index = distances.idxmin()
        nearest_distance = float(distances.loc[nearest_index])
        threshold = float(self.settings["field"]["note_auto_link_m"])
        nearest = self.candidates.loc[nearest_index]
        linked = nearest_distance < threshold
        note = {
            "note_id": str(uuid.uuid4()),
            "recorded_at": _iso_now(self.clock),
            "representative": str(representative).strip(),
            "latitude": float(latitude),
            "longitude": float(longitude),
            "tag": tag,
            "text": note_text,
            "linked_osm_id": str(nearest["osm_id"]) if linked else None,
            "linked_business_name": str(nearest["name"]) if linked else None,
            "link_distance_m": round(nearest_distance, 3) if linked else None,
            "evidence_status": "FIELD_OBSERVED",
        }
        payload = self._load_notes()
        payload["notes"].append(note)
        self._write_notes(payload)
        self._append_event(
            {
                "schema_version": 2,
                "event_id": note["note_id"],
                "event_type": "location_note",
                **{key: value for key, value in note.items() if key != "note_id"},
            }
        )
        return note

    def note_history(self, osm_id: str | None = None) -> list[dict[str, Any]]:
        notes = self._load_notes()["notes"]
        if osm_id is not None:
            notes = [note for note in notes if str(note.get("linked_osm_id")) == str(osm_id)]
        return sorted(notes, key=lambda note: (str(note["recorded_at"]), str(note["note_id"])), reverse=True)

    def _validate_bant(self, bant: Mapping[str, Any]) -> tuple[dict[str, Any], int, str]:
        allowed = {
            "authority": {"score", "role"},
            "need": {"score", "space_type", "size_range", "why"},
            "timeline": {"score", "expiry_or_window"},
            "budget": {"score", "rent_range"},
        }
        if set(bant) != set(allowed):
            raise ValueError("BANT must define authority, need, timeline, and budget")
        cleaned: dict[str, Any] = {}
        score = 0
        for criterion, fields in allowed.items():
            value = bant[criterion]
            if not isinstance(value, Mapping) or set(value) != fields:
                raise ValueError(f"BANT {criterion} fields must be exactly {sorted(fields)}")
            try:
                criterion_score = int(value["score"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"BANT {criterion} score must be an integer") from exc
            if criterion_score not in {0, 1, 2, 3}:
                raise ValueError(f"BANT {criterion} score must be from 0 to 3")
            cleaned_value = {key: str(item).strip() for key, item in value.items() if key != "score"}
            if any(len(item) > 250 for item in cleaned_value.values()):
                raise ValueError(f"BANT {criterion} text exceeds 250 characters")
            cleaned[criterion] = {"score": criterion_score, **cleaned_value}
            score += criterion_score
        return cleaned, score, qualification_tier(score, self.settings)

    def record_call(
        self,
        osm_id: str,
        representative: str,
        outcome: str,
        callback_due: str = "",
        bant: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        candidate = self._candidate(osm_id)
        if not str(candidate["phone"]).strip():
            raise ValueError("call outcome requires a callable business phone")
        allowed = {str(value) for value in self.settings["funnel"]["call_outcomes"]}
        if outcome not in allowed:
            raise ValueError(f"call outcome must be one of {sorted(allowed)}")
        prior_dm = any(
            event.get("event_type") == "call"
            and event.get("osm_id") == str(osm_id)
            and event.get("outcome") in {"dm_conversation", "meeting_booked"}
            for event in self.events()
        )
        if bant is not None and not (prior_dm or outcome in {"dm_conversation", "meeting_booked"}):
            raise ValueError("BANT fields are locked until a decision-maker conversation")
        if outcome == "callback" and not callback_due:
            raise ValueError("callback outcome requires callback_due")
        if callback_due:
            _parse_date(callback_due, "callback_due")
        clean_bant: dict[str, Any] | None = None
        bant_score = 0
        tier = "not_started"
        if bant is not None:
            clean_bant, bant_score, tier = self._validate_bant(bant)
        if outcome == "meeting_booked":
            funnel_stage = "appointment"
        elif clean_bant is not None and bant_score >= int(
            self.settings["funnel"]["bant_thresholds"]["develop_minimum"]
        ):
            funnel_stage = "qualified"
        elif outcome in {"dm_conversation"}:
            funnel_stage = "connected"
        else:
            funnel_stage = "call_attempt"
        recorded_at = _iso_now(self.clock)
        feedback = self._feedback_record(
            candidate,
            representative,
            recorded_at,
            decision_maker_reached=str(
                outcome in {"dm_conversation", "meeting_booked"}
            ).lower(),
            conversation_completed=str(
                outcome in {"dm_conversation", "meeting_booked"}
            ).lower(),
            follow_up_required=str(outcome == "callback").lower(),
            appointment_booked=str(outcome == "meeting_booked").lower(),
            outcome=outcome,
            follow_up_due=callback_due,
            notes=f"Terminal call outcome; BANT score={bant_score if bant is not None else 'not captured'}",
        )
        guarded = append_feedback(self.engine_config, feedback)
        event = {
            "schema_version": 2,
            "event_id": str(uuid.uuid4()),
            "event_type": "call",
            "recorded_at": recorded_at,
            "representative": str(representative).strip(),
            "osm_id": str(candidate["osm_id"]),
            "business_name": str(candidate["name"]),
            "outcome": outcome,
            "callback_due": callback_due or None,
            "bant": clean_bant,
            "bant_score": bant_score,
            "qualification_tier": tier,
            "funnel_stage": funnel_stage,
            "quarantined": _as_bool(guarded["quarantined"]),
            "anomaly_reason": guarded["anomaly_reason"],
            "evidence_status": guarded["evidence_status"],
        }
        return self._append_event(event)

    def call_list(self, as_of_date: str) -> list[dict[str, Any]]:
        target = _parse_date(as_of_date, "as_of_date")
        if self.events_path.exists():
            stat = self.events_path.stat()
            cache_key = (True, int(stat.st_mtime_ns), int(stat.st_size), target.isoformat())
        else:
            cache_key = (False, 0, 0, target.isoformat())
        if cache_key == self._call_list_cache_key:
            return [dict(row) for row in self._call_list_cache]
        callbacks: dict[str, date] = {}
        latest_bant: dict[str, tuple[int, str]] = {}
        for event in self.events():
            osm_id = str(event.get("osm_id", ""))
            if event.get("event_type") != "call" or not osm_id:
                continue
            if event.get("callback_due"):
                callbacks[osm_id] = _parse_date(str(event["callback_due"]), "callback_due")
            if event.get("bant") is not None:
                latest_bant[osm_id] = (
                    int(event.get("bant_score", 0)),
                    str(event.get("qualification_tier", "not_started")),
                )
        work = self.candidates[
            self.candidates["phone"].astype(str).str.strip().ne("")
        ][["osm_id", "name", "phone", "p_close"]].copy()
        work["osm_id"] = work["osm_id"].astype(str)
        callback_strings = {key: value.isoformat() for key, value in callbacks.items()}
        work["callback_due"] = work["osm_id"].map(callback_strings).fillna("")
        callback_dates = pd.to_datetime(work["callback_due"], errors="coerce")
        work["callback_due_now"] = callback_dates.le(pd.Timestamp(target)).fillna(False)
        work["bant_score"] = work["osm_id"].map(
            {key: value[0] for key, value in latest_bant.items()}
        ).fillna(0).astype(int)
        work["qualification_tier"] = work["osm_id"].map(
            {key: value[1] for key, value in latest_bant.items()}
        ).fillna("not_started")
        work["business_name"] = work["name"].astype(str)
        work["phone"] = work["phone"].astype(str)
        work["tel_uri"] = "tel:" + work["phone"].str.strip()
        work["p_close"] = pd.to_numeric(work["p_close"], errors="coerce").fillna(0.0).round(8)
        work["p_close_label"] = "HEURISTIC"
        work["_due_sort"] = work["callback_due"].replace("", "9999-12-31")
        work = work.sort_values(
            ["callback_due_now", "_due_sort", "p_close", "osm_id"],
            ascending=[False, True, False, True],
            kind="mergesort",
        )
        columns = [
            "osm_id",
            "business_name",
            "phone",
            "tel_uri",
            "p_close",
            "p_close_label",
            "callback_due",
            "callback_due_now",
            "bant_score",
            "qualification_tier",
        ]
        rows = work[columns].to_dict(orient="records")
        for row in rows:
            if not row["callback_due"]:
                row["callback_due"] = None
            row["callback_due_now"] = bool(row["callback_due_now"])
        self._call_list_cache_key = cache_key
        self._call_list_cache = [dict(row) for row in rows]
        return rows

    def manager_view(self, as_of_date: str) -> dict[str, Any]:
        """Aggregate an auditable live field/call view without counting quarantine."""

        target = _parse_date(as_of_date, "as_of_date")
        day_events = [
            event
            for event in self.events()
            if str(event.get("recorded_at", ""))[:10] == target.isoformat()
        ]
        valid = [event for event in day_events if not _as_bool(event.get("quarantined", False))]
        representatives = sorted(
            {str(event.get("representative", "")).strip() for event in day_events}
            - {""}
        )
        rows: list[dict[str, Any]] = []
        for representative in representatives:
            events = [event for event in valid if event.get("representative") == representative]
            timestamps = sorted(str(event.get("recorded_at", "")) for event in events)
            elapsed_hours = 1.0
            if len(timestamps) > 1:
                start = datetime.fromisoformat(timestamps[0])
                end = datetime.fromisoformat(timestamps[-1])
                elapsed_hours = max(1.0, (end - start).total_seconds() / 3600.0)
            appointments = sum(
                event.get("outcome") == "meeting_booked" for event in events
            )
            row = {
                "representative": representative,
                "call_attempts": sum(event.get("event_type") == "call" for event in events),
                "connections": sum(
                    event.get("outcome") in {"dm_conversation", "meeting_booked"}
                    for event in events
                ),
                "qualified": sum(event.get("funnel_stage") == "qualified" for event in events),
                "visits": sum(event.get("event_type") == "checkin" for event in events),
                "appointments": appointments,
                "sales_velocity_per_hour": round(appointments / elapsed_hours, 4),
            }
            rows.append(row)
        leaderboard = sorted(
            (dict(row) for row in rows),
            key=lambda row: (
                -int(row["appointments"]),
                -int(row["qualified"]),
                -int(row["connections"]),
                -int(row["visits"]),
                str(row["representative"]),
            ),
        )
        contacted = {str(event.get("osm_id", "")) for event in valid if event.get("osm_id")}
        coverage: list[dict[str, Any]] = []
        for municipality, group in self.candidates.groupby("municipality", sort=True):
            ids = set(group["osm_id"].astype(str))
            covered = len(ids.intersection(contacted))
            coverage.append(
                {
                    "municipality": str(municipality),
                    "universe": int(len(group)),
                    "contacted": int(covered),
                    "coverage_rate": round(covered / len(group), 6) if len(group) else 0.0,
                }
            )
        return {
            "as_of": target.isoformat(),
            "representatives": rows,
            "leaderboard": leaderboard,
            "review_queue": [
                event for event in day_events if _as_bool(event.get("quarantined", False))
            ],
            "coverage_matrix": coverage,
        }
