#!/usr/bin/env python3
"""TDD contract for the v6 Terminal read path."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

import pandas as pd

from terminal_service import TerminalService, heuristic_close_probability, load_terminal_config
from terminal_app import create_server


class TerminalReadPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.candidates_path = self.root / "terminal_candidates.csv"
        rows = []
        for index, values in enumerate(
            [
                ("node/1", "Alpha Works", "Mississauga", "office", "leasing_landlord", 82.0, 0.88, "416-555-0101", "2026-10-01", 43.60, -79.61),
                ("node/2", "Beta Foods", "Toronto", "food_service", "leasing_tenant", 71.0, 0.64, "", "", 43.66, -79.38),
                ("node/3", "Gamma Industrial", "Hamilton", "industrial/warehouse", "buyer", 67.0, 0.74, "905-555-0103", "2027-02-15", 43.25, -79.87),
                ("node/4", "Delta Retail", "Toronto", "retail", "investor", 55.0, 0.51, "", "", 43.68, -79.42),
            ],
            start=1,
        ):
            osm_id, name, city, category, engine, priority, confidence, phone, expiry, lat, lon = values
            row = {
                "rank": index,
                "IN_ROUTE": index == 1,
                "route_position": 1 if index == 1 else 0,
                "osm_id": osm_id,
                "name": name,
                "full_address": f"{index} Main Street, {city}, ON",
                "address_quality": "complete",
                "municipality": city,
                "coverage_tier": 1,
                "category": category,
                "recommended_engine": engine,
                "priority_score": priority,
                "risk_adjusted_score": priority * 3,
                "uncertainty_index": 1 - confidence,
                "confidence_score": confidence,
                "confidence_band": "High" if confidence >= 0.8 else "Medium" if confidence >= 0.55 else "Low",
                "eligible_for_daily_selection": True,
                "lease_expiry_date": expiry,
                "lease_expiry_score": 0.9 if expiry else 0.0,
                "transit_distance_km": 0.2,
                "transit_access_score": 0.8,
                "vacancy_context_status": "UNAVAILABLE_NEUTRAL",
                "vacancy_context_score": 0.5,
                "chain_flag": False,
                "chain_basis": "none",
                "website": f"https://{name.split()[0].lower()}.example" if index != 4 else "",
                "phone": phone,
                "source_url": f"https://www.openstreetmap.org/node/{index}",
                "municipal_source_url": "https://example.gov/open-data",
                "municipal_match": index != 4,
                "municipal_match_type": "building_permit_proximity" if index != 4 else "none",
                "municipal_record_id": f"permit-{index}" if index != 4 else "",
                "municipal_event_date": "2026-06-01" if index != 4 else "",
                "local_business_count": 20 + index,
                "market_change_flag": index == 3,
                "market_change_score": 0.7 if index == 3 else 0.1,
                "lat": lat,
                "lon": lon,
            }
            for family, raw, contribution in [
                ("fit", 0.7, 18.0),
                ("intent", 0.6, 15.0),
                ("reachability", 0.8, 12.0),
                ("timing", 0.9 if expiry else 0.3, 14.0 if expiry else 5.0),
                ("mandate_value", 0.7, 16.0),
                ("cost", 0.2, -3.0),
            ]:
                row[f"family_{family}"] = raw
                row[f"contribution_{family}"] = contribution
            rows.append(row)
        pd.DataFrame(rows).to_csv(self.candidates_path, index=False)

        self.config_path = self.root / "terminal.yaml"
        self.config_path.write_text(
            "\n".join(
                [
                    f'candidates_path: "{self.candidates_path}"',
                    f'events_path: "{self.root / "events.jsonl"}"',
                    f'notes_path: "{self.root / "notes.json"}"',
                    "p_close:",
                    '  stage_label: "HEURISTIC"',
                    "  intercept: -2.5",
                    "  features:",
                    "    priority_score: {weight: 1.4, minimum: 0, maximum: 100}",
                    "    confidence_score: {weight: 1.0, minimum: 0, maximum: 1}",
                    "    lease_expiry_score: {weight: 0.8, minimum: 0, maximum: 1}",
                    "    phone_present: {weight: 0.4, minimum: 0, maximum: 1}",
                    "    bant_score: {weight: 1.2, minimum: 0, maximum: 12}",
                    "  calibration_minimum_real_outcomes: 200",
                    "mandate_value_cad:",
                    "  buyer: 120000",
                    "  seller: 110000",
                    "  investor: 150000",
                    "  leasing_landlord: 80000",
                    "  leasing_tenant: 70000",
                    "verification_grades:",
                    "  A: 0.80",
                    "  B: 0.60",
                    "  C: 0.00",
                    "pagination:",
                    "  default_page_size: 2",
                    "  maximum_page_size: 100",
                    "map:",
                    "  maximum_points: 5000",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        self.service = TerminalService(self.config_path)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_configured_close_heuristic_is_monotonic_and_labeled(self) -> None:
        config = load_terminal_config(self.config_path)
        low = heuristic_close_probability(
            {"priority_score": 30, "confidence_score": 0.4, "lease_expiry_score": 0, "phone": ""},
            config,
            bant_score=0,
        )
        high = heuristic_close_probability(
            {"priority_score": 90, "confidence_score": 0.9, "lease_expiry_score": 1, "phone": "x"},
            config,
            bant_score=12,
        )
        self.assertEqual(low["stage_label"], "HEURISTIC")
        self.assertEqual(high["stage_label"], "HEURISTIC")
        self.assertGreater(high["p_close"], low["p_close"])
        self.assertTrue(0 < low["p_close"] < 1)
        self.assertTrue(0 < high["p_close"] < 1)

    def test_server_side_pagination_sort_and_filters(self) -> None:
        result = self.service.query_candidates(
            page=1,
            per_page=2,
            filters={"municipality": "Toronto"},
            sort_by="p_close",
            sort_direction="desc",
        )
        self.assertEqual(result["universe_total"], 4)
        self.assertEqual(result["filtered_total"], 2)
        self.assertEqual(len(result["records"]), 2)
        self.assertGreaterEqual(result["records"][0]["p_close"], result["records"][1]["p_close"])
        for record in result["records"]:
            self.assertEqual(record["municipality"], "Toronto")
            self.assertEqual(record["p_close_label"], "HEURISTIC")
            self.assertGreater(record["expected_value_cad"], 0)
            self.assertIn(record["verification_grade"], {"A", "B", "C"})

        buyer = self.service.query_candidates(
            page=1,
            per_page=100,
            filters={"deal_type": "buyer", "has_phone": True},
        )
        self.assertEqual([row["osm_id"] for row in buyer["records"]], ["node/3"])

    def test_dossier_contains_exact_contributions_timeline_and_why_today(self) -> None:
        dossier = self.service.get_dossier("node/1")
        self.assertEqual(set(dossier["score_contributions"]), {"fit", "intent", "reachability", "timing", "mandate_value", "cost"})
        self.assertEqual(dossier["score_contributions"]["fit"]["points"], 18.0)
        self.assertEqual(dossier["p_close_label"], "HEURISTIC")
        self.assertIn("expiry", dossier["why_today"].lower())
        self.assertEqual(dossier["expiry_timeline"]["date"], "2026-10-01")
        self.assertEqual(dossier["vacancy_context"]["status"], "UNAVAILABLE_NEUTRAL")
        self.assertIn("source_url", dossier["evidence"])
        self.assertIn("probable_bant", dossier["intel"])
        json.dumps(dossier)

    def test_map_points_are_bounded_and_include_heuristic_probability(self) -> None:
        payload = self.service.map_points(bounds=(43.0, -80.0, 44.0, -79.0), limit=3)
        self.assertEqual(payload["matching_points"], 4)
        self.assertEqual(len(payload["points"]), 3)
        self.assertTrue(payload["truncated"])
        self.assertTrue(all(point["p_close_label"] == "HEURISTIC" for point in payload["points"]))
        self.assertTrue(all("lat" in point and "lon" in point for point in payload["points"]))

    def test_http_read_api_and_local_static_shell(self) -> None:
        server = create_server(self.service, host="127.0.0.1", port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(f"{base}/api/health", timeout=3) as response:
                health = json.load(response)
            self.assertEqual(health["status"], "ok")
            self.assertEqual(health["universe_rows"], 4)
            self.assertEqual(health["p_close_stage"], "HEURISTIC")

            with urlopen(
                f"{base}/api/candidates?page=1&per_page=2&municipality=Toronto",
                timeout=3,
            ) as response:
                table = json.load(response)
            self.assertEqual(table["filtered_total"], 2)

            with urlopen(f"{base}/api/dossier?osm_id={quote('node/1')}", timeout=3) as response:
                dossier = json.load(response)
            self.assertEqual(dossier["osm_id"], "node/1")

            with urlopen(
                f"{base}/api/map-points?south=43&west=-80&north=44&east=-79&limit=3",
                timeout=3,
            ) as response:
                points = json.load(response)
            self.assertEqual(points["returned_points"], 3)

            with urlopen(base, timeout=3) as response:
                index = response.read().decode("utf-8")
            self.assertIn("CRE Territory Terminal", index)
            self.assertNotIn("https://", index)
            self.assertNotIn("cdn", index.casefold())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
