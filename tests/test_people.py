from __future__ import annotations

import unittest

import pandas as pd

from people import RepProfile, assign_territories, build_rep_daily_routes, collision_candidates


class PeopleLayerTests(unittest.TestCase):
    def test_assignments_are_balanced_and_overlap_free(self) -> None:
        candidates = pd.DataFrame(
            [
                {
                    "osm_id": f"node/{index}", "name": f"Business {index}",
                    "full_address": f"{index} Test Street", "municipality": "Toronto",
                    "category": "retail", "recommended_engine": "buyer",
                    "lat": 43.6 + index / 10000, "lon": -79.5,
                    "priority_score": 100 - index, "risk_adjusted_score": 120 - index,
                    "confidence_score": 0.7, "ranking_score": 100 - index,
                }
                for index in range(20)
            ]
        )
        reps = [
            RepProfile("A", "West", 43.6, -79.6, "09:00", "17:00"),
            RepProfile("B", "East", 43.6, -79.4, "09:00", "17:00"),
        ]
        result = assign_territories(candidates, reps, region="Southern Ontario", per_rep=10)
        self.assertEqual(result["osm_id"].nunique(), 20)
        self.assertEqual(result.groupby("territory_representative").size().to_dict(), {"A": 10, "B": 10})
        self.assertTrue({"region", "zone", "territory", "cluster"}.issubset(result.columns))
        routes = build_rep_daily_routes(result, daily_count=10)
        self.assertEqual(len(routes), 20)
        self.assertFalse(routes["osm_id"].duplicated().any())
        self.assertTrue(routes.groupby("territory_representative")["osm_id"].nunique().eq(10).all())

    def test_collision_cooldown_is_global_across_reps(self) -> None:
        feedback = pd.DataFrame([{"osm_id": "node/1", "representative": "A", "visited": "true", "recorded_at": "2026-07-10T12:00:00Z", "outcome": "completed"}])
        self.assertEqual(collision_candidates(feedback, "2026-07-19", 30), {"node/1"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
