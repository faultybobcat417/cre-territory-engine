#!/usr/bin/env python3
"""TDD contract for exporting exact full-universe Terminal evidence."""

from __future__ import annotations

import unittest

import pandas as pd

from engine import build_address_quality_report, build_terminal_candidate_export


class TerminalExportTests(unittest.TestCase):
    def test_export_has_exact_family_values_for_every_candidate(self) -> None:
        rows = []
        for index in range(3):
            row = {
                "osm_id": f"node/{index}",
                "name": f"Business {index}",
                "full_address": f"{index} Main Street, Mississauga, ON",
                "address_quality": "complete",
                "municipality": "Mississauga",
                "category": "office",
                "recommended_engine": "leasing_landlord",
                "engine_suppression_reason": "",
                "priority_score": 60 + index,
                "ranking_score": 100 + index,
                "risk_adjusted_score": 200 + index,
                "uncertainty_index": 0.2,
                "confidence_score": 0.8,
                "confidence_band": "High",
                "lease_expiry_date": "",
                "lease_expiry_score": 0.0,
                "transit_distance_km": 0.2,
                "transit_access_score": 0.8,
                "vacancy_context_status": "UNAVAILABLE_NEUTRAL",
                "vacancy_context_score": 0.5,
                "chain_flag": False,
                "chain_basis": "none",
                "website": "",
                "phone": "",
                "source_url": f"https://www.openstreetmap.org/node/{index}",
                "fetched_at": "2026-07-19T12:00:00+00:00",
                "source_timestamp": "2026-07-19T12:00:00+00:00",
                "source_reliability": 0.78,
                "snapshot_age_days": 0.5,
                "freshness_score": 0.99,
                "municipal_source_url": "",
                "municipal_fetched_at": "",
                "municipal_source_modified_at": "",
                "municipal_match": False,
                "municipal_match_type": "none",
                "municipal_record_id": "",
                "municipal_event_date": "",
                "local_business_count": 10,
                "market_change_flag": False,
                "market_change_score": 0.0,
                "lat": 43.5 + index / 100,
                "lon": -79.6,
            }
            for engine, probability in {
                "buyer": 0.1,
                "seller": 0.1,
                "investor": 0.1,
                "leasing_landlord": 0.6,
                "leasing_tenant": 0.1,
            }.items():
                row[f"probability_{engine}"] = probability
            for family in ("fit", "intent", "reachability", "timing", "mandate_value", "cost"):
                row[f"family_{family}"] = 0.5
                row[f"contribution_{family}"] = -2.0 if family == "cost" else 10.0
            rows.append(row)
        universe = pd.DataFrame(rows)
        routed = universe.iloc[[1]].copy()
        routed["route_position"] = 1
        export = build_terminal_candidate_export(
            universe,
            routed,
            eligible_ids={"node/0", "node/1"},
            tier_by_municipality={"Mississauga": 1},
        )
        self.assertEqual(len(export), 3)
        self.assertTrue(export["osm_id"].is_unique)
        self.assertEqual(export.loc[export["osm_id"].eq("node/1"), "route_position"].item(), 1)
        self.assertTrue(export.loc[export["osm_id"].eq("node/0"), "eligible_for_daily_selection"].item())
        for family in ("fit", "intent", "reachability", "timing", "mandate_value", "cost"):
            self.assertIn(f"family_{family}", export)
            self.assertIn(f"contribution_{family}", export)
        self.assertIn("lat", export)
        self.assertIn("lon", export)
        self.assertIn("address_quality", export)
        self.assertIn("fetched_at", export)
        self.assertIn("snapshot_age_days", export)
        for engine in ("buyer", "seller", "investor", "leasing_landlord", "leasing_tenant"):
            self.assertIn(f"probability_{engine}", export)

        quality = build_address_quality_report(export, ["Mississauga", "Toronto"])
        self.assertEqual(quality["municipality"].tolist(), ["Mississauga", "Toronto"])
        self.assertEqual(quality.loc[quality["municipality"].eq("Mississauga"), "candidate_rows"].item(), 3)
        self.assertEqual(quality.loc[quality["municipality"].eq("Toronto"), "candidate_rows"].item(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
