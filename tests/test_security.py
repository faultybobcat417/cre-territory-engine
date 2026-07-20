#!/usr/bin/env python3
"""Security release gates for loopback scope, CSRF, CSP, and secrets."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from security_scan import repository_files, scan_files


ROOT = Path(__file__).resolve().parents[1]


class SecurityGateTests(unittest.TestCase):
    def test_repository_contains_no_recognized_secrets(self) -> None:
        self.assertEqual(scan_files(repository_files(ROOT), ROOT), [])

    def test_scanner_detects_a_secret_without_echoing_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.txt"
            path.write_text("key=" + "AKIA" + "A" * 16 + "\n", encoding="utf-8")
            findings = scan_files([path], Path(directory))
        self.assertEqual(findings, [{"type": "aws_access_key", "path": "fixture.txt", "line": 1}])

    def test_server_enforces_local_scope_csrf_and_strict_csp(self) -> None:
        source = (ROOT / "terminal_app.py").read_text(encoding="utf-8")
        self.assertIn('args.host not in {"127.0.0.1", "localhost", "::1"}', source)
        self.assertIn('X-CSRF-Token', source)
        self.assertIn("form-action 'self'", source)
        self.assertIn("frame-ancestors 'none'", source)
        self.assertNotIn('style="', (ROOT / "terminal" / "static" / "app.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
