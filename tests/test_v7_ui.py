#!/usr/bin/env python3
"""Static wiring contracts for the complete v7 field Terminal shell."""

from __future__ import annotations

import unittest
from pathlib import Path


class V7UIContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = Path("terminal/static/index.html").read_text(encoding="utf-8")
        cls.js = Path("terminal/static/app.js").read_text(encoding="utf-8")

    def test_all_primary_workspaces_and_action_surfaces_exist(self) -> None:
        for view in ("terminal", "calls", "manager", "admin"):
            self.assertIn(f'data-view="{view}"', self.html)
            self.assertIn(f'id="view-{view}"', self.html)
        for identifier in (
            "checkin-actions",
            "pin-dialog",
            "call-list",
            "bant-form",
            "manager-content",
            "admin-content",
            "sync-now",
            "run-engine",
        ):
            self.assertIn(f'id="{identifier}"', self.html)

    def test_field_call_pin_manager_and_admin_endpoints_are_wired(self) -> None:
        for endpoint in (
            "/api/actions/checkin",
            "/api/actions/note",
            "/api/actions/call",
            "/api/actions/sync",
            "/api/notes",
            "/api/call-list",
            "/api/manager",
            "/api/admin",
            "/api/config",
        ):
            self.assertIn(endpoint, self.js)
        self.assertIn('map.on("dblclick"', self.js)
        self.assertIn('map.on("contextmenu"', self.js)
        self.assertIn("navigator.geolocation", self.js)
        self.assertIn("tel_uri", self.js)
        self.assertIn("See more", self.js)

    def test_mutations_use_csrf_and_bant_is_progressively_unlocked(self) -> None:
        self.assertIn('"X-CSRF-Token":state.csrf', self.js)
        self.assertIn("setBantUnlocked", self.js)
        self.assertIn("dm_conversation", self.js)
        self.assertIn("meeting_booked", self.js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
