from __future__ import annotations

import unittest

import pandas as pd

from engine import load_config
from operations import build_week_plan


class FollowUpTests(unittest.TestCase):
    def test_overdue_follow_up_is_first_in_day_plan(self) -> None:
        config = load_config("config.yaml")
        rows = []
        for index in range(60):
            rows.append(
                {
                    "osm_id": f"node/{index}",
                    "name": f"Business {index}",
                    "full_address": f"{index + 1} Test Road, Mississauga, ON",
                    "municipality": "Mississauga",
                    "category": "office" if index % 2 else "retail",
                    "recommended_engine": "leasing_landlord" if index % 2 else "investor",
                    "priority_score": 100 - index,
                    "ranking_score": 100 - index,
                    "lat": 43.58 + index / 10000,
                    "lon": -79.64 + index / 10000,
                }
            )
        feedback = pd.DataFrame(
            [
                {
                    "osm_id": "node/59",
                    "outcome": "follow_up",
                    "failure_reason": "",
                    "follow_up_required": "true",
                    "follow_up_due": "2026-07-01",
                    "quarantined": "false",
                }
            ]
        )
        plan = build_week_plan(pd.DataFrame(rows), config, feedback)
        first_day = plan[plan["day_number"].eq(1)].sort_values("route_position")
        self.assertEqual(first_day.iloc[0]["osm_id"], "node/59")
        self.assertTrue(bool(first_day.iloc[0]["overdue_follow_up"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
