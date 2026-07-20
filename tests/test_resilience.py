#!/usr/bin/env python3
"""Contracts for bounded network retry, backoff, and per-source breakers."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import requests

from adapters.base import MunicipalityAdapter
from network_resilience import CircuitOpenError, ResilientHTTPClient


class _Response:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code
        self.headers: dict[str, str] = {}
        self.content = b"ok"

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}", response=self)


class _Session:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    def request(self, method: str, url: str, **kwargs: object) -> _Response:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome  # type: ignore[return-value]


class ResilienceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = {
            "maximum_attempts": 3,
            "base_delay_seconds": 0.1,
            "maximum_delay_seconds": 1.0,
            "retry_status_codes": [408, 429, 500, 502, 503, 504],
            "circuit_breaker": {"failure_threshold": 2, "reset_seconds": 60},
        }

    def test_transient_failures_retry_with_exponential_backoff(self) -> None:
        session = _Session(
            [requests.Timeout("one"), requests.ConnectionError("two"), _Response(200)]
        )
        delays: list[float] = []
        client = ResilientHTTPClient(self.settings, session=session, sleeper=delays.append)
        response = client.request("GET", "https://example.test/data", timeout=2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(session.calls, 3)
        self.assertEqual(delays, [0.1, 0.2])
        self.assertEqual(client.receipts[-1]["status"], "accepted")

    def test_repeated_source_failure_opens_only_that_sources_circuit(self) -> None:
        session = _Session(
            [requests.Timeout("a"), requests.Timeout("b"), requests.Timeout("c"),
             requests.Timeout("d"), requests.Timeout("e"), requests.Timeout("f")]
        )
        client = ResilientHTTPClient(self.settings, session=session, sleeper=lambda _: None)
        for _ in range(2):
            with self.assertRaises(requests.RequestException):
                client.request("GET", "https://down.example/data")
        calls_before = session.calls
        with self.assertRaises(CircuitOpenError):
            client.request("GET", "https://down.example/other")
        self.assertEqual(session.calls, calls_before)

    def test_failed_live_refresh_reuses_only_a_hash_verified_prior_snapshot(self) -> None:
        class FailedAdapter(MunicipalityAdapter):
            municipality = "Test City"
            adapter_name = "failed_test_adapter"

            def fetch_normalized(self, snapshot_date, network_settings):
                raise requests.Timeout("source unavailable")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dated = root / "test_city" / "2026-07-18"
            dated.mkdir(parents=True)
            snapshot = dated / "municipal.csv"
            pd.DataFrame([{"municipal_id": "one"}]).to_csv(snapshot, index=False)
            (dated / "receipt.json").write_text(
                json.dumps(
                    {
                        "rows": 1,
                        "snapshot_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                    }
                ),
                encoding="utf-8",
            )
            result = FailedAdapter().run("2026-07-19", root, self.settings)
        self.assertEqual(result.source_status, "DEGRADED_VERIFIED_PRIOR_SNAPSHOT")
        self.assertEqual(result.snapshot_path, snapshot)


if __name__ == "__main__":
    unittest.main(verbosity=2)
