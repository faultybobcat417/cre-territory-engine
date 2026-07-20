#!/usr/bin/env python3
"""TDD contracts for the v7 manager and durable Sheets-sync completion layer."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from engine import load_config
from terminal_events import TerminalEventStore
from terminal_sync import SheetsSyncQueue


class V7CompletionContracts(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.queue_path = self.root / "sheets_queue.jsonl"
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
                    "p_close": 0.50,
                },
                {
                    "osm_id": "node/2",
                    "name": "Beta Foods",
                    "full_address": "2 King Street, Toronto, ON",
                    "municipality": "Toronto",
                    "category": "food_service",
                    "recommended_engine": "leasing_tenant",
                    "lat": 43.6500,
                    "lon": -79.3800,
                    "phone": "416-555-0102",
                    "p_close": 0.40,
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
                "call_outcomes": ["no_answer", "gatekeeper", "callback", "dm_conversation", "meeting_booked"],
                "bant_thresholds": {"pursue_minimum": 9, "develop_minimum": 6},
            },
            "sheets": {
                "enabled": False,
                "spreadsheet_id": "",
                "access_token_env": "CRE_TERMINAL_SHEETS_TOKEN",
                "queue_path": str(self.queue_path),
                "tabs": {"events": "EVENTS", "notes": "NOTES"},
                "retry": {"maximum_attempts": 3, "base_delay_seconds": 0.01},
                "circuit_breaker": {"failure_threshold": 2, "reset_seconds": 60},
            },
        }
        self.store = TerminalEventStore(
            self.settings,
            self.candidates,
            engine_config,
            clock=lambda: datetime(2026, 7, 19, 14, 30, tzinfo=timezone.utc),
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_events_and_notes_queue_for_sheets_without_faking_a_live_sync(self) -> None:
        self.store.record_call("node/1", "East Rep", "no_answer")
        self.store.add_location_note(
            "East Rep", 43.6001, -79.6001, "gate/access", "Use east loading gate."
        )
        queued = [json.loads(line) for line in self.queue_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([item["tab"] for item in queued], ["EVENTS", "NOTES"])
        status = self.store.sync.flush()
        self.assertEqual(status["status"], "UNAVAILABLE_NOT_CONFIGURED")
        self.assertEqual(status["queued"], 2)
        self.assertEqual(len(self.store.sync.pending()), 2)

    def test_flush_retries_then_removes_only_acknowledged_rows(self) -> None:
        attempts: list[str] = []

        def transport(tab: str, row: dict[str, object]) -> None:
            attempts.append(tab)
            if len(attempts) == 1:
                raise TimeoutError("transient")

        sync = SheetsSyncQueue(self.settings["sheets"], transport=transport, sleeper=lambda _: None)
        sync.enqueue("EVENTS", {"event_id": "one"})
        receipt = sync.flush(force_enabled=True)
        self.assertEqual(receipt["status"], "FLUSHED")
        self.assertEqual(receipt["flushed"], 1)
        self.assertEqual(receipt["remaining"], 0)
        self.assertEqual(len(attempts), 2)

    def test_manager_view_excludes_quarantine_and_surfaces_review_queue(self) -> None:
        self.store.record_checkin(
            "node/1", "East Rep", "visited", 43.6001, -79.6001, "gps"
        )
        self.store.record_checkin(
            "node/2", "West Rep", "visited", 44.0, -80.0, "gps"
        )
        self.store.clock = lambda: datetime(2026, 7, 19, 16, 0, tzinfo=timezone.utc)
        self.store.record_call("node/1", "East Rep", "meeting_booked")
        view = self.store.manager_view("2026-07-19")
        east = next(row for row in view["representatives"] if row["representative"] == "East Rep")
        self.assertEqual(east["visits"], 1)
        self.assertEqual(east["appointments"], 1)
        self.assertEqual(view["leaderboard"][0]["representative"], "East Rep")
        self.assertEqual(len(view["review_queue"]), 1)
        self.assertEqual(view["review_queue"][0]["representative"], "West Rep")
        self.assertIn("coverage_matrix", view)


if __name__ == "__main__":
    unittest.main(verbosity=2)
