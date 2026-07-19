from __future__ import annotations

import unittest

from health import failures


class HealthTests(unittest.TestCase):
    def test_killed_required_source_fails_loudly(self) -> None:
        self.assertEqual(failures({"sources": [{"name": "killed", "required": True, "status": "failed"}]}), ["killed=failed"])

    def test_optional_source_does_not_kill_run(self) -> None:
        self.assertEqual(failures({"sources": [{"name": "optional", "required": False, "status": "failed"}]}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
