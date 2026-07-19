from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from signals import add_v5_signals


class V5SignalTests(unittest.TestCase):
    def test_field_expiry_changes_timing_signal_and_transit_is_live(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            transit = root / "transit.csv"
            vacancy = root / "vacancy.csv"
            pd.DataFrame([{"lat": 43.6, "lon": -79.6, "source_url": "https://example.test/official-gtfs"}]).to_csv(transit, index=False)
            pd.DataFrame([{"municipality": "Toronto", "context_score": 0.7, "evidence_status": "MEASURED_MARKET_CONTEXT", "source_url": "https://example.test/vacancy"}]).to_csv(vacancy, index=False)
            frame = pd.DataFrame(
                [
                    {"osm_id": "node/1", "name": "Example Business", "category": "office", "municipality": "Toronto", "lat": 43.6001, "lon": -79.6001, "brand": ""},
                    {"osm_id": "node/2", "name": "Example Business", "category": "office", "municipality": "Toronto", "lat": 43.61, "lon": -79.61, "brand": ""},
                    {"osm_id": "node/3", "name": "Example Business", "category": "office", "municipality": "Toronto", "lat": 43.62, "lon": -79.62, "brand": ""},
                ]
            )
            feedback = pd.DataFrame([{"osm_id": "node/1", "recorded_at": "2026-07-01T12:00:00Z", "lease_expiry_date": "2028-01-19", "evidence_status": "FIELD_OBSERVED", "quarantined": "false"}])
            config = {"v5_signals": {"transit_stops_path": str(transit), "vacancy_context_path": str(vacancy), "transit_decay_km": 0.75, "neutral_vacancy_score": 0.5, "chain_minimum_locations": 3, "default_expiry_curve_months": {"lead": 12, "width": 8}, "expiry_curves_months": {"office": {"lead": 18, "width": 10}}}}
            scored, degraded, receipt = add_v5_signals(frame, config, feedback, pd.Timestamp("2026-07-19T23:59:00Z"))
            self.assertGreater(scored.loc[0, "lease_expiry_score"], 0.95)
            self.assertGreater(scored.loc[0, "transit_access_score"], 0.95)
            self.assertEqual(scored.loc[0, "vacancy_context_score"], 0.7)
            self.assertTrue(scored["chain_flag"].all())
            self.assertEqual(receipt["lease_expiry"]["matched_candidates"], 1)
            self.assertNotIn("transit_stop_source_unavailable", degraded)


if __name__ == "__main__":
    unittest.main(verbosity=2)
