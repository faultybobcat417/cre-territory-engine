#!/usr/bin/env python3
"""Configured retry/backoff and independent circuit breakers for HTTP sources."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

import requests


class CircuitOpenError(RuntimeError):
    """Raised without network I/O while one source's breaker is open."""


class ResilientHTTPClient:
    def __init__(
        self,
        settings: Mapping[str, Any],
        session: Any | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.maximum_attempts = int(settings.get("maximum_attempts", 0))
        self.base_delay_seconds = float(settings.get("base_delay_seconds", -1))
        self.maximum_delay_seconds = float(settings.get("maximum_delay_seconds", -1))
        self.retry_status_codes = {int(value) for value in settings.get("retry_status_codes", [])}
        breaker = settings.get("circuit_breaker", {})
        self.failure_threshold = int(breaker.get("failure_threshold", 0))
        self.reset_seconds = float(breaker.get("reset_seconds", 0))
        if self.maximum_attempts < 1:
            raise ValueError("network.maximum_attempts must be positive")
        if self.base_delay_seconds < 0 or self.maximum_delay_seconds < self.base_delay_seconds:
            raise ValueError("network backoff settings are invalid")
        if not self.retry_status_codes:
            raise ValueError("network.retry_status_codes cannot be empty")
        if self.failure_threshold < 1 or self.reset_seconds <= 0:
            raise ValueError("network circuit-breaker settings are invalid")
        self.session = session or requests.Session()
        self.sleeper = sleeper
        self.monotonic = monotonic
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}
        self.receipts: list[dict[str, Any]] = []

    def _source(self, url: str) -> str:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("network URL must be absolute HTTP(S)")
        return f"{parsed.scheme}://{parsed.netloc}"

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        source = self._source(url)
        now = self.monotonic()
        opened = self._opened_at.get(source)
        if opened is not None:
            if now - opened < self.reset_seconds:
                raise CircuitOpenError(f"circuit open for {source}")
            self._opened_at.pop(source, None)
            self._failures[source] = 0
        started = time.perf_counter()
        last_error: requests.RequestException | None = None
        attempts = 0
        for attempts in range(1, self.maximum_attempts + 1):
            try:
                response = self.session.request(method, url, **kwargs)
                response.raise_for_status()
                self._failures[source] = 0
                self.receipts.append(
                    {
                        "source": source,
                        "url": url,
                        "method": method.upper(),
                        "status": "accepted",
                        "attempts": attempts,
                        "http_status": int(response.status_code),
                        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "duration_seconds": round(time.perf_counter() - started, 6),
                    }
                )
                return response
            except requests.RequestException as exc:
                last_error = exc
                status = getattr(exc.response, "status_code", None)
                retryable = status is None or int(status) in self.retry_status_codes
                if not retryable or attempts >= self.maximum_attempts:
                    break
                delay = min(
                    self.maximum_delay_seconds,
                    self.base_delay_seconds * (2 ** (attempts - 1)),
                )
                self.sleeper(delay)
        self._failures[source] = self._failures.get(source, 0) + 1
        if self._failures[source] >= self.failure_threshold:
            self._opened_at[source] = self.monotonic()
        self.receipts.append(
            {
                "source": source,
                "url": url,
                "method": method.upper(),
                "status": "failed",
                "attempts": attempts,
                "error": f"{type(last_error).__name__}: {last_error}",
                "circuit_open": source in self._opened_at,
                "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "duration_seconds": round(time.perf_counter() - started, 6),
            }
        )
        if last_error is None:
            raise requests.RequestException(f"request failed for {url}")
        raise last_error
