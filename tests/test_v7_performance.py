#!/usr/bin/env python3
"""Regression contracts for v7 Terminal startup and cached read performance."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from terminal_service import (
    TerminalService,
    _vectorized_close_probabilities,
    heuristic_close_probability,
)


class _EventStore:
    def __init__(self, path: Path, candidates: pd.DataFrame) -> None:
        self.events_path = path
        self.candidates = candidates.copy()
        self.read_count = 0

    def events(self) -> list[dict[str, object]]:
        self.read_count += 1
        return [
            {
                "event_type": "call",
                "osm_id": "node/2",
                "funnel_stage": "qualified",
                "bant": {"captured": True},
                "bant_score": 8,
                "qualification_tier": "develop",
                "quarantined": False,
            }
        ]


class V7PerformanceContracts(unittest.TestCase):
    def setUp(self) -> None:
        self.probability = {
            "p_close": {
                "stage_label": "HEURISTIC",
                "intercept": -2.5,
                "features": {
                    "priority_score": {"weight": 1.4, "minimum": 0, "maximum": 100},
                    "confidence_score": {"weight": 1.0, "minimum": 0, "maximum": 1},
                    "lease_expiry_score": {"weight": 0.8, "minimum": 0, "maximum": 1},
                    "phone_present": {"weight": 0.4, "minimum": 0, "maximum": 1},
                    "bant_score": {"weight": 1.2, "minimum": 0, "maximum": 12},
                },
            }
        }
        self.frame = pd.DataFrame(
            [
                {
                    "osm_id": "node/1",
                    "priority_score": 20,
                    "confidence_score": 0.4,
                    "lease_expiry_score": 0,
                    "phone": "",
                    "mandate_value_cad": 100000,
                },
                {
                    "osm_id": "node/2",
                    "priority_score": 80,
                    "confidence_score": 0.9,
                    "lease_expiry_score": 1,
                    "phone": "416-555-0102",
                    "mandate_value_cad": 120000,
                },
            ]
        )

    def test_vectorized_close_probability_matches_scalar_contract(self) -> None:
        bant = np.array([0.0, 8.0])
        actual = _vectorized_close_probabilities(self.frame, self.probability, bant)
        expected = np.array(
            [
                heuristic_close_probability(row, self.probability, bant[index])["p_close"]
                for index, (_, row) in enumerate(self.frame.iterrows())
            ]
        )
        np.testing.assert_array_equal(actual, expected)

    def test_refresh_is_vectorized_and_skips_unchanged_event_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            service = object.__new__(TerminalService)
            service.config = self.probability
            service.candidates = self.frame.copy()
            service.candidates["p_close"] = _vectorized_close_probabilities(
                service.candidates, service.config, np.zeros(len(service.candidates))
            )
            service.candidates["expected_value_cad"] = (
                service.candidates["p_close"] * service.candidates["mandate_value_cad"]
            ).round(2)
            service._base_p_close = service.candidates["p_close"].to_numpy(copy=True)
            service._base_funnel_stage = np.where(
                service.candidates["phone"].astype(str).str.strip().ne(""),
                "callable",
                "universe",
            )
            service._by_id = {
                str(value): index for index, value in service.candidates["osm_id"].items()
            }
            service._event_state_signature = None
            service.event_store = _EventStore(path, service.candidates)

            original_iterrows = service.candidates.iterrows

            def fail_iterrows():
                raise AssertionError("full candidate iterrows is forbidden during event refresh")

            service.candidates.iterrows = fail_iterrows
            try:
                service._refresh_event_state()
                service._refresh_event_state()
            finally:
                service.candidates.iterrows = original_iterrows

            self.assertEqual(service.event_store.read_count, 1)
            self.assertEqual(service.candidates.loc[1, "funnel_stage"], "qualified")
            self.assertEqual(service.candidates.loc[1, "bant_score"], 8)
            self.assertGreater(service.candidates.loc[1, "p_close"], service._base_p_close[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
