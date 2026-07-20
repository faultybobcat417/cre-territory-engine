#!/usr/bin/env python3
"""TDD contract for v6 field, note, call, and BANT workflows."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

from engine import load_config
from terminal_events import TerminalEventStore, qualification_tier
from terminal_app import create_server
from terminal_schemas import validate_response


class TerminalEventTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.candidates = pd.DataFrame(
            [
                {
                    "osm_id": "node/1",
                    "name": "Alpha Works",
                    "full_address": "1 Main Street, Mississauga, ON",
                    "municipality": "Mississauga",
                    "category": "office",
                    "recommended_engine": "leasing_landlord",
                    "lat": 43.6000,
                    "lon": -79.6000,
                    "phone": "416-555-0101",
                    "p_close": 0.40,
                },
                {
                    "osm_id": "node/2",
                    "name": "Beta Foods",
                    "full_address": "2 Main Street, Mississauga, ON",
                    "municipality": "Mississauga",
                    "category": "food_service",
                    "recommended_engine": "leasing_tenant",
                    "lat": 43.6100,
                    "lon": -79.6100,
                    "phone": "905-555-0102",
                    "p_close": 0.20,
                },
                {
                    "osm_id": "node/3",
                    "name": "Gamma Retail",
                    "full_address": "3 Main Street, Mississauga, ON",
                    "municipality": "Mississauga",
                    "category": "retail",
                    "recommended_engine": "investor",
                    "lat": 43.6200,
                    "lon": -79.6200,
                    "phone": "",
                    "p_close": 0.60,
                },
            ]
        )
        engine_config = load_config("config.yaml")
        engine_config["feedback_path"] = str(self.root / "feedback.csv")
        engine_config["update_log_path"] = str(self.root / "updates.jsonl")
        self.settings = {
            "events_path": str(self.root / "events.jsonl"),
            "notes_path": str(self.root / "notes.json"),
            "field": {
                "checkin_max_distance_m": 500,
                "note_auto_link_m": 50,
                "note_tags": ["gate/access", "contact", "hazard", "opportunity", "general"],
                "checkin_outcomes": ["visited", "not_home", "not_interested"],
            },
            "funnel": {
                "call_outcomes": [
                    "no_answer",
                    "gatekeeper",
                    "callback",
                    "dm_conversation",
                    "meeting_booked",
                ],
                "bant_thresholds": {"pursue_minimum": 9, "develop_minimum": 6},
            },
        }
        self.now = datetime(2026, 7, 19, 14, 30, tzinfo=timezone.utc)
        self.store = TerminalEventStore(
            self.settings,
            self.candidates,
            engine_config,
            clock=lambda: self.now,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_checkin_gps_mismatch_quarantine_and_manual_fallback(self) -> None:
        valid = self.store.record_checkin(
            "node/1",
            "East Territory Rep",
            "visited",
            latitude=43.6001,
            longitude=-79.6001,
            location_source="gps",
        )
        self.assertEqual(valid["recorded_at"], "2026-07-19T14:30:00+00:00")
        self.assertFalse(valid["quarantined"])
        self.assertEqual(valid["location_source"], "gps")
        self.assertLess(valid["distance_to_business_m"], 500)

        mismatch = self.store.record_checkin(
            "node/2",
            "East Territory Rep",
            "not_home",
            latitude=43.7000,
            longitude=-79.7000,
            location_source="gps",
        )
        self.assertTrue(mismatch["quarantined"])
        self.assertIn("checkin_distance_exceeds_500m", mismatch["anomaly_reason"])

        manual = self.store.record_checkin(
            "node/3",
            "West Territory Rep",
            "not_interested",
            location_source="manual",
        )
        self.assertFalse(manual["quarantined"])
        self.assertEqual(manual["location_source"], "manual")
        self.assertIsNone(manual["distance_to_business_m"])

        feedback = pd.read_csv(self.root / "feedback.csv", keep_default_na=False)
        self.assertEqual(len(feedback), 3)
        self.assertEqual(feedback["quarantined"].astype(str).str.casefold().tolist(), ["false", "true", "false"])
        self.assertIn("location_source=manual", feedback.iloc[2]["notes"])

    def test_pin_note_persists_history_and_links_within_50m(self) -> None:
        first = self.store.add_location_note(
            "East Territory Rep",
            latitude=43.6001,
            longitude=-79.6001,
            tag="gate/access",
            text="Loading entrance is on the east side.",
        )
        self.assertEqual(first["linked_osm_id"], "node/1")
        self.assertLess(first["link_distance_m"], 50)

        self.now = datetime(2026, 7, 19, 15, 0, tzinfo=timezone.utc)
        second = self.store.add_location_note(
            "East Territory Rep",
            latitude=43.60012,
            longitude=-79.60012,
            tag="opportunity",
            text="Unit signage indicates expansion work.",
        )
        self.assertEqual(second["linked_osm_id"], "node/1")
        history = self.store.note_history(osm_id="node/1")
        self.assertEqual([note["tag"] for note in history], ["opportunity", "gate/access"])
        self.assertTrue(all(note["text"] for note in history))
        payload = json.loads((self.root / "notes.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], 2)
        self.assertEqual(len(payload["notes"]), 2)

    def test_bant_locked_until_conversation_then_scored(self) -> None:
        bant = {
            "authority": {"score": 3, "role": "business real-estate decision-maker"},
            "need": {"score": 2, "space_type": "office", "size_range": "5k-10k sf", "why": "growth"},
            "timeline": {"score": 3, "expiry_or_window": "2026 Q4"},
            "budget": {"score": 1, "rent_range": "not yet confirmed"},
        }
        with self.assertRaisesRegex(ValueError, "locked"):
            self.store.record_call(
                "node/1", "East Territory Rep", "no_answer", bant=bant
            )
        event = self.store.record_call(
            "node/1", "East Territory Rep", "dm_conversation", bant=bant
        )
        self.assertEqual(event["bant_score"], 9)
        self.assertEqual(event["qualification_tier"], "pursue")
        self.assertEqual(event["funnel_stage"], "qualified")
        self.assertEqual(qualification_tier(12, self.settings), "pursue")
        self.assertEqual(qualification_tier(8, self.settings), "develop")
        self.assertEqual(qualification_tier(5, self.settings), "nurture")

    def test_callback_resurfaces_on_due_day_ahead_of_probability_rank(self) -> None:
        self.store.record_call(
            "node/2",
            "East Territory Rep",
            "callback",
            callback_due="2026-07-20",
        )
        before = self.store.call_list("2026-07-19")
        self.assertFalse(before[0]["callback_due_now"])
        due = self.store.call_list("2026-07-20")
        self.assertEqual(due[0]["osm_id"], "node/2")
        self.assertTrue(due[0]["callback_due_now"])
        self.assertEqual(due[0]["p_close_label"], "HEURISTIC")
        events = self.store.events()
        self.assertEqual(events[-1]["outcome"], "callback")
        self.assertEqual(events[-1]["recorded_at"], "2026-07-19T14:30:00+00:00")

    def test_http_action_bar_wires_to_validated_store_with_csrf(self) -> None:
        class ActionService:
            def __init__(self, candidates: pd.DataFrame, store: TerminalEventStore):
                self.candidates = candidates
                self.event_store = store
                self.config = {
                    "p_close": {"stage_label": "HEURISTIC"},
                    "pagination": {"default_page_size": 50},
                }

        server = create_server(ActionService(self.candidates, self.store), port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(f"{base}/api/health", timeout=3) as response:
                health = json.load(response)
            token = health["csrf_token"]

            def post(path: str, payload: dict[str, object]) -> dict[str, object]:
                request = Request(
                    f"{base}{path}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-CSRF-Token": token},
                    method="POST",
                )
                with urlopen(request, timeout=3) as response:
                    return json.load(response)

            checkin = post(
                "/api/actions/checkin",
                {
                    "osm_id": "node/1",
                    "representative": "East Territory Rep",
                    "outcome": "visited",
                    "latitude": 43.6001,
                    "longitude": -79.6001,
                    "location_source": "gps",
                },
            )
            self.assertEqual(checkin["event_type"], "checkin")
            validate_response("event", checkin)

            note = post(
                "/api/actions/note",
                {
                    "representative": "East Territory Rep",
                    "latitude": 43.6001,
                    "longitude": -79.6001,
                    "tag": "contact",
                    "text": "Reception is reached from the north entrance.",
                },
            )
            self.assertEqual(note["linked_osm_id"], "node/1")
            validate_response("note", note)

            call = post(
                "/api/actions/call",
                {
                    "osm_id": "node/2",
                    "representative": "East Territory Rep",
                    "outcome": "callback",
                    "callback_due": "2026-07-20",
                },
            )
            self.assertEqual(call["outcome"], "callback")
            validate_response("event", call)
            with urlopen(f"{base}/api/call-list?as_of=2026-07-20", timeout=3) as response:
                call_list = json.load(response)
            self.assertEqual(call_list["records"][0]["osm_id"], "node/2")
            self.assertEqual(call_list["total"], 2)
            self.assertEqual(call_list["page"], 1)
            validate_response("call_list", call_list)

            with urlopen(f"{base}/api/notes?osm_id=node%2F1", timeout=3) as response:
                notes = json.load(response)
            self.assertEqual(notes["records"][0]["linked_osm_id"], "node/1")
            validate_response("notes", notes)

            with urlopen(f"{base}/api/manager?as_of=2026-07-19", timeout=3) as response:
                manager = json.load(response)
            self.assertIn("leaderboard", manager)
            self.assertIn("coverage_matrix", manager)
            validate_response("manager", manager)

            sync = post("/api/actions/sync", {})
            self.assertEqual(sync["status"], "UNAVAILABLE_NOT_CONFIGURED")
            validate_response("sync", sync)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
