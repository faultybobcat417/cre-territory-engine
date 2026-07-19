from __future__ import annotations

import unittest

from workbook_validation import validate_xlsx_tables


class WorkbookXmlTests(unittest.TestCase):
    def test_generated_workbook_table_parts_are_strictly_valid(self) -> None:
        receipt = validate_xlsx_tables("outputs/2026-07-18/daily_list.xlsx")
        self.assertEqual(receipt["table_count"], 7)
        self.assertTrue(all(table["headers_exact"] for table in receipt["tables"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
