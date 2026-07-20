#!/usr/bin/env python3
"""Durable Google Sheets outbox with bounded retry and circuit breaking.

The queue is always truthful: when Sheets is disabled or credentials are absent,
rows remain on disk and the returned status says why nothing was transmitted.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import quote

import requests

from engine import EngineError


class SheetsSyncQueue:
    """Append-only local outbox that acknowledges rows only after a live append."""

    def __init__(
        self,
        settings: Mapping[str, Any],
        transport: Callable[[str, dict[str, object]], None] | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = dict(settings)
        self.enabled = bool(self.settings.get("enabled", False))
        self.spreadsheet_id = str(self.settings.get("spreadsheet_id", "")).strip()
        self.access_token_env = str(self.settings.get("access_token_env", "")).strip()
        self.queue_path = Path(str(self.settings.get("queue_path", "")))
        if not str(self.queue_path):
            raise EngineError("sheets.queue_path is required")
        tabs = self.settings.get("tabs", {})
        if not isinstance(tabs, Mapping) or set(tabs) != {"events", "notes"}:
            raise EngineError("sheets.tabs must define exactly events and notes")
        self.tabs = {str(key): str(value).strip() for key, value in tabs.items()}
        if not all(self.tabs.values()):
            raise EngineError("Sheets tab names cannot be blank")
        retry = self.settings.get("retry", {})
        self.maximum_attempts = int(retry.get("maximum_attempts", 0))
        self.base_delay_seconds = float(retry.get("base_delay_seconds", -1))
        breaker = self.settings.get("circuit_breaker", {})
        self.failure_threshold = int(breaker.get("failure_threshold", 0))
        self.reset_seconds = float(breaker.get("reset_seconds", 0))
        if self.maximum_attempts < 1 or self.base_delay_seconds < 0:
            raise EngineError("Sheets retry settings are invalid")
        if self.failure_threshold < 1 or self.reset_seconds <= 0:
            raise EngineError("Sheets circuit-breaker settings are invalid")
        self.transport = transport or self._google_append
        self.sleeper = sleeper
        self._lock = threading.RLock()
        self._consecutive_failures = 0
        self._circuit_opened_at: float | None = None

    def enqueue(self, tab: str, payload: Mapping[str, object]) -> dict[str, object]:
        if tab not in set(self.tabs.values()):
            raise ValueError(f"unsupported Sheets tab: {tab}")
        row: dict[str, object] = {
            "queue_id": str(uuid.uuid4()),
            "queued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tab": tab,
            "payload": dict(payload),
        }
        serialized = json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False)
        with self._lock:
            self.queue_path.parent.mkdir(parents=True, exist_ok=True)
            with self.queue_path.open("a", encoding="utf-8") as handle:
                handle.write(serialized + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        return row

    def pending(self) -> list[dict[str, object]]:
        with self._lock:
            if not self.queue_path.exists():
                return []
            rows: list[dict[str, object]] = []
            for number, line in enumerate(
                self.queue_path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise EngineError(f"invalid Sheets queue JSON on line {number}") from exc
                if not isinstance(value, dict) or not {
                    "queue_id",
                    "queued_at",
                    "tab",
                    "payload",
                }.issubset(value):
                    raise EngineError(f"invalid Sheets queue row on line {number}")
                rows.append(value)
            return rows

    def _rewrite(self, rows: list[dict[str, object]]) -> None:
        self.queue_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.queue_path.with_suffix(self.queue_path.suffix + ".tmp")
        temporary.write_text(
            "".join(
                json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
                for row in rows
            ),
            encoding="utf-8",
        )
        os.replace(temporary, self.queue_path)

    def _google_append(self, tab: str, row: dict[str, object]) -> None:
        token = os.environ.get(self.access_token_env, "")
        if not token:
            raise RuntimeError(f"missing access token environment variable {self.access_token_env}")
        range_name = quote(f"{tab}!A:C", safe="")
        spreadsheet = quote(self.spreadsheet_id, safe="")
        url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet}/values/"
            f"{range_name}:append"
        )
        payload = row.get("payload", {})
        response = requests.post(
            url,
            params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
            headers={"Authorization": f"Bearer {token}"},
            json={
                "majorDimension": "ROWS",
                "values": [
                    [
                        row.get("queued_at", ""),
                        row.get("queue_id", ""),
                        json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False),
                    ]
                ],
            },
            timeout=20,
        )
        response.raise_for_status()

    def flush(self, force_enabled: bool = False) -> dict[str, object]:
        with self._lock:
            rows = self.pending()
            if not (self.enabled or force_enabled):
                return {
                    "status": "UNAVAILABLE_NOT_CONFIGURED",
                    "queued": len(rows),
                    "flushed": 0,
                    "remaining": len(rows),
                }
            if self.transport == self._google_append and (
                not self.spreadsheet_id
                or not self.access_token_env
                or not os.environ.get(self.access_token_env, "")
            ):
                return {
                    "status": "UNAVAILABLE_CREDENTIALS",
                    "queued": len(rows),
                    "flushed": 0,
                    "remaining": len(rows),
                }
            now = time.monotonic()
            if self._circuit_opened_at is not None:
                if now - self._circuit_opened_at < self.reset_seconds:
                    return {
                        "status": "CIRCUIT_OPEN",
                        "queued": len(rows),
                        "flushed": 0,
                        "remaining": len(rows),
                    }
                self._circuit_opened_at = None
                self._consecutive_failures = 0
            remaining: list[dict[str, object]] = []
            flushed = 0
            errors: list[str] = []
            for row_index, row in enumerate(rows):
                acknowledged = False
                for attempt in range(1, self.maximum_attempts + 1):
                    try:
                        self.transport(str(row["tab"]), row)
                        acknowledged = True
                        self._consecutive_failures = 0
                        break
                    except Exception as exc:  # the receipt records the exact adapter failure
                        self._consecutive_failures += 1
                        errors.append(f"{type(exc).__name__}: {exc}")
                        if self._consecutive_failures >= self.failure_threshold:
                            self._circuit_opened_at = time.monotonic()
                            break
                        if attempt < self.maximum_attempts:
                            self.sleeper(self.base_delay_seconds * (2 ** (attempt - 1)))
                if acknowledged:
                    flushed += 1
                else:
                    remaining.extend(rows[row_index:])
                    break
            self._rewrite(remaining)
            return {
                "status": "FLUSHED" if not remaining else "DEGRADED_RETRY_QUEUED",
                "queued": len(rows),
                "flushed": flushed,
                "remaining": len(remaining),
                "errors": errors[-3:],
            }
