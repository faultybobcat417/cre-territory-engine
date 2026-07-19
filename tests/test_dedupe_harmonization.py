from __future__ import annotations

import unittest

import pandas as pd

from adapters.hamilton import category as hamilton_category
from adapters.toronto import category as toronto_category
from dedupe import canonicalize_candidates
from fetch_data import classify


class DedupeAndHarmonizationTests(unittest.TestCase):
    def test_cross_border_same_business_merges_deterministically(self) -> None:
        frame = pd.DataFrame(
            [
                {"name": "Boundary Foods Inc.", "lat": 43.70000, "lon": -79.70000, "municipality": "Toronto", "osm_id": "node/2", "source_reliability": 0.78, "full_address": "1 Border Road, Toronto, ON", "address_postcode": "L0L 0L0", "address_quality": "complete_with_postcode"},
                {"name": "Boundary Foods", "lat": 43.70005, "lon": -79.70005, "municipality": "Vaughan", "osm_id": "node/1", "source_reliability": 0.90, "full_address": "1 Border Rd, Vaughan, ON", "address_postcode": "L0L 0L0", "address_quality": "complete_with_postcode"},
            ]
        )
        canonical, log = canonicalize_candidates(frame)
        self.assertEqual(len(canonical), 1)
        self.assertEqual(canonical.iloc[0]["osm_id"], "node/1")
        self.assertEqual(len(log), 1)
        self.assertEqual(log.iloc[0]["rule"], "same_name+postcode")

    def test_category_mappings_land_in_frozen_set(self) -> None:
        self.assertEqual(classify({"amenity": "restaurant"})[0], "food_service")
        self.assertEqual(toronto_category("RETAIL STORE"), "retail")
        self.assertEqual(hamilton_category("Medical Offices"), "medical")


if __name__ == "__main__":
    unittest.main(verbosity=2)
