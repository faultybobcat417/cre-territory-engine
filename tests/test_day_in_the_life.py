#!/usr/bin/env python3
"""Automated v7 full-day field simulation through the real local HTTP API."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

import pandas as pd
import yaml

from engine import execute_engine
from terminal_app import create_server
from terminal_service import TerminalService


class DayInTheLifeTests(unittest.TestCase):
    def test_complete_rep_day_persists_rolls_up_syncs_and_regenerates(self) -> None:
        receipts: list[dict[str, object]] = []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base_engine = Path("config.yaml").resolve()
            engine_config = root / "engine.yaml"
            feedback_path = root / "feedback.csv"
            engine_config.write_text(
                "\n".join(
                    [
                        f'extends: "{base_engine}"',
                        'date: "2026-07-18"',
                        f'feedback_path: "{feedback_path}"',
                        f'update_log_path: "{root / "updates.jsonl"}"',
                        f'location_notes_path: "{root / "engine_notes.json"}"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            rows: list[dict[str, object]] = []
            categories = [
                "office",
                "food_service",
                "medical",
                "retail",
                "services",
                "industrial/warehouse",
                "office",
                "retail",
            ]
            engines = [
                "leasing_landlord",
                "leasing_tenant",
                "buyer",
                "investor",
                "seller",
                "buyer",
                "leasing_landlord",
                "leasing_tenant",
            ]
            for index, (category, engine) in enumerate(zip(categories, engines, strict=True), start=1):
                row: dict[str, object] = {
                    "rank": index,
                    "IN_ROUTE": index <= 3,
                    "route_position": index if index <= 3 else 0,
                    "osm_id": f"node/{index}",
                    "name": f"Business {index}",
                    "full_address": f"{index} Main Street, Mississauga, ON",
                    "address_quality": "complete_street_address",
                    "municipality": "Mississauga" if index != 8 else "Toronto",
                    "coverage_tier": 1,
                    "category": category,
                    "recommended_engine": engine,
                    "engine_suppression_reason": "",
                    "priority_score": 90 - index,
                    "risk_adjusted_score": 140 - index,
                    "uncertainty_index": 0.25,
                    "confidence_score": 0.78,
                    "confidence_band": "Medium",
                    "eligible_for_daily_selection": True,
                    "lat": 43.6000 + index / 1000,
                    "lon": -79.6000 - index / 1000,
                    "lease_expiry_date": "",
                    "lease_expiry_score": 0.0,
                    "transit_distance_km": 0.2,
                    "transit_access_score": 0.8,
                    "vacancy_context_status": "UNAVAILABLE_NEUTRAL",
                    "vacancy_context_score": 0.5,
                    "chain_flag": False,
                    "chain_basis": "none",
                    "website": "",
                    "phone": f"416-555-01{index:02d}",
                    "source_url": f"https://www.openstreetmap.org/node/{index}",
                    "fetched_at": "2026-07-18T12:00:00+00:00",
                    "source_timestamp": "2026-07-18T12:00:00+00:00",
                    "source_reliability": 0.78,
                    "snapshot_age_days": 0.5,
                    "freshness_score": 0.99,
                    "municipal_source_url": "https://example.gov/open-data",
                    "municipal_match": False,
                    "municipal_match_type": "none",
                    "municipal_record_id": "",
                    "municipal_event_date": "",
                    "municipal_fetched_at": "",
                    "municipal_source_modified_at": "",
                    "local_business_count": 25,
                    "local_density_score": 0.6,
                    "corridor_access_score": 0.7,
                    "competitive_saturation_proxy": 0.3,
                    "permit_count_recent": 0,
                    "permit_count_baseline": 0,
                    "permit_rate_ratio": 0.0,
                    "market_change_score": 0.0,
                    "market_change_flag": False,
                    "p_need": 0.6,
                    "p_reach": 0.7,
                    "mandate_value_index": 0.6,
                }
                for family, raw, points in (
                    ("fit", 0.7, 18.0),
                    ("intent", 0.6, 15.0),
                    ("reachability", 0.8, 12.0),
                    ("timing", 0.4, 8.0),
                    ("mandate_value", 0.6, 10.0),
                    ("cost", 0.2, -3.0),
                ):
                    row[f"family_{family}"] = raw
                    row[f"contribution_{family}"] = points
                rows.append(row)
            candidates_path = root / "terminal_candidates.csv"
            pd.DataFrame(rows).to_csv(candidates_path, index=False)
            terminal_config = root / "terminal.yaml"
            terminal_config.write_text(
                yaml.safe_dump(
                    {
                        "candidates_path": str(candidates_path),
                        "events_path": str(root / "events.jsonl"),
                        "notes_path": str(root / "notes.json"),
                        "engine_config_path": str(engine_config),
                        "representative": "Day Test Rep",
                        "observability": {"log_path": str(root / "server.jsonl")},
                        "field": {
                            "checkin_max_distance_m": 500,
                            "note_auto_link_m": 50,
                            "checkin_outcomes": ["visited", "not_home", "not_interested"],
                            "note_tags": ["gate/access", "contact", "hazard", "opportunity", "general"],
                        },
                        "sheets": {
                            "enabled": True,
                            "spreadsheet_id": "TEST_ONLY",
                            "access_token_env": "CRE_TERMINAL_TEST_TOKEN",
                            "queue_path": str(root / "sync.jsonl"),
                            "tabs": {"events": "EVENTS", "notes": "NOTES"},
                            "retry": {"maximum_attempts": 3, "base_delay_seconds": 0.01},
                            "circuit_breaker": {"failure_threshold": 3, "reset_seconds": 60},
                        },
                        "funnel": {
                            "call_outcomes": ["no_answer", "gatekeeper", "callback", "dm_conversation", "meeting_booked"],
                            "bant_thresholds": {"pursue_minimum": 9, "develop_minimum": 6},
                        },
                        "category_contact_windows": {},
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
                            "calibration_minimum_real_outcomes": 200,
                        },
                        "mandate_value_cad": {
                            "buyer": 120000,
                            "seller": 110000,
                            "investor": 150000,
                            "leasing_landlord": 80000,
                            "leasing_tenant": 70000,
                        },
                        "verification_grades": {"A": 0.8, "B": 0.6, "C": 0.0},
                        "pagination": {"default_page_size": 5, "maximum_page_size": 100},
                        "map": {"maximum_points": 5000, "maximum_clusters": 100, "base_geometry_path": ""},
                        "admin": {"editable_paths": [], "engine_timeout_seconds": 900, "run_health_path": ""},
                    },
                    sort_keys=False,
                ),
                encoding="utf-8",
            )
            service = TerminalService(terminal_config)
            transmitted: list[tuple[str, str]] = []
            assert service.event_store is not None and service.event_store.sync is not None
            service.event_store.sync.transport = lambda tab, row: transmitted.append((tab, str(row["queue_id"])))
            server = create_server(service, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_address[1]}"

            def get(path: str) -> object:
                with urlopen(f"{base}{path}", timeout=5) as response:
                    return json.load(response)

            def post(path: str, payload: dict[str, object], token: str) -> object:
                request = Request(
                    f"{base}{path}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-CSRF-Token": token},
                    method="POST",
                )
                with urlopen(request, timeout=5) as response:
                    return json.load(response)

            try:
                health = get("/api/health")
                assert isinstance(health, dict)
                token = str(health["csrf_token"])
                self.assertEqual(health["universe_rows"], 8)
                receipts.append({"step": "launch", "status": "PASS", "rows": 8})

                route = get("/api/map-view?south=43&west=-80&north=44&east=-79&zoom=9")
                assert isinstance(route, dict)
                self.assertEqual(len(route["route_points"]), 3)
                filtered = get("/api/candidates?municipality=Toronto&page=1&per_page=5")
                assert isinstance(filtered, dict)
                self.assertEqual(filtered["filtered_total"], 1)
                receipts.append({"step": "route_and_filter", "status": "PASS"})

                for osm_id in ("node/1", "node/2", "node/3"):
                    dossier = get(f"/api/dossier?osm_id={quote(osm_id)}")
                    assert isinstance(dossier, dict)
                    self.assertEqual(dossier["osm_id"], osm_id)
                receipts.append({"step": "three_dossiers", "status": "PASS"})

                bant = {
                    "authority": {"score": 3, "role": "confirmed CRE decision-maker"},
                    "need": {"score": 2, "space_type": "office", "size_range": "5k-10k sf", "why": "growth"},
                    "timeline": {"score": 3, "expiry_or_window": "2026 Q4"},
                    "budget": {"score": 1, "rent_range": "not yet confirmed"},
                }
                calls = [
                    ("node/1", "no_answer", "", None),
                    ("node/2", "gatekeeper", "", None),
                    ("node/3", "callback", "2026-07-20", None),
                    ("node/4", "dm_conversation", "", bant),
                    ("node/5", "meeting_booked", "", bant),
                ]
                for offset, (osm_id, outcome, due, captured_bant) in enumerate(calls):
                    service.event_store.clock = lambda offset=offset: datetime(
                        2026, 7, 19, 13 + offset, 0, tzinfo=timezone.utc
                    )
                    post(
                        "/api/actions/call",
                        {"osm_id": osm_id, "representative": "Day Test Rep", "outcome": outcome, "callback_due": due, "bant": captured_bant},
                        token,
                    )
                receipts.append({"step": "five_calls", "status": "PASS"})

                service.event_store.clock = lambda: datetime(2026, 7, 19, 18, 0, tzinfo=timezone.utc)
                legit = post(
                    "/api/actions/checkin",
                    {"osm_id": "node/6", "representative": "Day Test Rep", "outcome": "visited", "latitude": 43.6061, "longitude": -79.6061, "location_source": "gps"},
                    token,
                )
                service.event_store.clock = lambda: datetime(2026, 7, 19, 19, 0, tzinfo=timezone.utc)
                spoofed = post(
                    "/api/actions/checkin",
                    {"osm_id": "node/7", "representative": "Day Test Rep", "outcome": "visited", "latitude": 44.0, "longitude": -80.0, "location_source": "gps"},
                    token,
                )
                assert isinstance(legit, dict) and isinstance(spoofed, dict)
                self.assertFalse(legit["quarantined"])
                self.assertTrue(spoofed["quarantined"])
                receipts.append({"step": "checkins", "status": "PASS", "spoof_quarantined": True})

                for index, (lat, lon, text) in enumerate(
                    [(43.6061, -79.6061, "Use east loading gate."), (43.6071, -79.6071, "Ask for property role, not personal details.")]
                ):
                    service.event_store.clock = lambda index=index: datetime(
                        2026, 7, 19, 20 + index, 0, tzinfo=timezone.utc
                    )
                    post(
                        "/api/actions/note",
                        {"representative": "Day Test Rep", "latitude": lat, "longitude": lon, "tag": "gate/access" if index == 0 else "contact", "text": text},
                        token,
                    )
                reloaded = TerminalService(terminal_config)
                persisted = reloaded.event_store.note_history() if reloaded.event_store else []
                self.assertEqual(len(persisted), 2)
                expanded = reloaded.get_dossier("node/6")
                self.assertEqual(len(expanded["notes"]), 1)
                receipts.append({"step": "pins_reload_history", "status": "PASS"})

                due = get("/api/call-list?as_of=2026-07-20&page=1&per_page=5")
                assert isinstance(due, dict)
                self.assertEqual(due["records"][0]["osm_id"], "node/3")
                self.assertTrue(due["records"][0]["callback_due_now"])
                manager = get("/api/manager?as_of=2026-07-19")
                assert isinstance(manager, dict)
                self.assertEqual(len(manager["review_queue"]), 1)
                self.assertEqual(manager["representatives"][0]["appointments"], 1)
                receipts.append({"step": "followup_and_manager", "status": "PASS"})

                sync = post("/api/actions/sync", {}, token)
                assert isinstance(sync, dict)
                self.assertEqual(sync["status"], "FLUSHED")
                self.assertEqual(sync["remaining"], 0)
                self.assertEqual(len(transmitted), 9)
                receipts.append({"step": "end_of_day_sync", "status": "PASS", "rows": 9})
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

            rerun = execute_engine(engine_config, write_outputs=False)
            self.assertEqual(rerun.manifest["feedback_rows"], 7)
            self.assertEqual(len(rerun.recommendations), 10)
            self.assertTrue((rerun.recommendations["route position"] == range(1, 11)).all())
            receipts.append({"step": "guarded_rerun_and_tomorrow", "status": "PASS", "feedback_rows": 7, "tomorrow_rows": 10})

        self.assertEqual(len(receipts), 9)
        self.assertTrue(all(row["status"] == "PASS" for row in receipts))
        print("DAY_IN_THE_LIFE_RECEIPT=" + json.dumps(receipts, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
