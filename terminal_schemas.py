"""Runtime-checkable response contracts for the Terminal JSON API.

The project deliberately avoids a web-framework dependency, so these schemas are
small Python contracts rather than framework-specific model classes.  They are
used by tests, documentation checks, and can also be called by adapters that
consume the local API.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


class APIContractError(ValueError):
    """Raised when a Terminal response violates its published contract."""


JSONType = type | tuple[type, ...]


@dataclass(frozen=True)
class ObjectSchema:
    required: Mapping[str, JSONType]


NUMBER = (int, float)


SCHEMAS: dict[str, ObjectSchema] = {
    "health": ObjectSchema(
        {
            "status": str,
            "universe_rows": int,
            "p_close_stage": str,
            "representative": str,
            "workflow": dict,
            "uptime_seconds": NUMBER,
            "offline_ready": bool,
            "csrf_token": str,
        }
    ),
    "config": ObjectSchema({"editable_paths": list, "values": dict}),
    "admin": ObjectSchema(
        {
            "run_health": dict,
            "sheets": dict,
            "config": dict,
            "universe_rows": int,
            "engine_job": dict,
            "observability": dict,
        }
    ),
    "candidates": ObjectSchema(
        {
            "universe_total": int,
            "filtered_total": int,
            "page": int,
            "per_page": int,
            "pages": int,
            "facets": dict,
            "records": list,
        }
    ),
    "dossier": ObjectSchema(
        {
            "osm_id": str,
            "business": str,
            "address": str,
            "municipality": str,
            "category": str,
            "deal_type": str,
            "priority_score": NUMBER,
            "confidence_score": NUMBER,
            "verification_grade": str,
            "p_close": NUMBER,
            "p_close_label": str,
            "p_close_method": str,
            "expected_value_cad": NUMBER,
            "score_contributions": dict,
            "expiry_timeline": dict,
            "vacancy_context": dict,
            "why_today": str,
            "intel": dict,
            "evidence": dict,
            "data_freshness": dict,
            "visit_history": list,
            "notes": list,
            "market_context": dict,
        }
    ),
    "map_points": ObjectSchema(
        {
            "matching_points": int,
            "returned_points": int,
            "truncated": bool,
            "points": list,
        }
    ),
    "event": ObjectSchema(
        {
            "event_id": str,
            "event_type": str,
            "recorded_at": str,
            "osm_id": str,
            "quarantined": bool,
            "evidence_status": str,
        }
    ),
    "note": ObjectSchema(
        {
            "note_id": str,
            "recorded_at": str,
            "representative": str,
            "latitude": NUMBER,
            "longitude": NUMBER,
            "tag": str,
            "text": str,
            "evidence_status": str,
        }
    ),
    "call_list": ObjectSchema(
        {
            "total": int,
            "due_total": int,
            "page": int,
            "per_page": int,
            "pages": int,
            "records": list,
        }
    ),
    "notes": ObjectSchema({"total": int, "records": list}),
    "manager": ObjectSchema(
        {
            "as_of": str,
            "representatives": list,
            "leaderboard": list,
            "review_queue": list,
            "coverage_matrix": list,
        }
    ),
    "sync": ObjectSchema(
        {"status": str, "queued": int, "flushed": int, "remaining": int}
    ),
}


def _matches_type(value: Any, expected: JSONType) -> bool:
    """Match JSON-facing types without treating booleans as numbers."""

    expected_types = expected if isinstance(expected, tuple) else (expected,)
    if isinstance(value, bool) and bool not in expected_types:
        return False
    return isinstance(value, expected_types)


def validate_response(name: str, payload: Any) -> None:
    """Validate required fields and JSON-facing types for one API response."""

    try:
        schema = SCHEMAS[name]
    except KeyError as exc:
        raise APIContractError(f"unknown Terminal response schema: {name}") from exc
    if not isinstance(payload, Mapping):
        raise APIContractError(f"{name} response must be a JSON object")
    missing = sorted(set(schema.required).difference(payload))
    if missing:
        raise APIContractError(f"{name} response missing required fields: {missing}")
    violations = [
        f"{field} expected {expected!r}, got {type(payload[field]).__name__}"
        for field, expected in schema.required.items()
        if not _matches_type(payload[field], expected)
    ]
    if violations:
        raise APIContractError(f"{name} response type errors: {'; '.join(violations)}")


__all__ = ["APIContractError", "SCHEMAS", "validate_response"]
