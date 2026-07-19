#!/usr/bin/env python3
"""Optional CRM-export sync; imports gspread only when an operator invokes it."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="outputs/2026-07-18/leads_export.csv")
    parser.add_argument("--spreadsheet-id", default=os.environ.get("CRE_GSHEET_ID", ""))
    parser.add_argument("--worksheet", default="Leads")
    args = parser.parse_args()
    if not args.spreadsheet_id:
        print("SYNC SKIPPED: pass --spreadsheet-id or set CRE_GSHEET_ID", file=sys.stderr)
        return 2
    try:
        import gspread  # type: ignore
    except ImportError:
        print("SYNC SKIPPED: optional dependency gspread is not installed", file=sys.stderr)
        return 2
    frame = pd.read_csv(Path(args.csv), keep_default_na=False)
    client = gspread.service_account()
    workbook = client.open_by_key(args.spreadsheet_id)
    worksheet = workbook.worksheet(args.worksheet)
    worksheet.clear()
    worksheet.update([frame.columns.tolist(), *frame.astype(str).values.tolist()])
    print(f"synced_rows={len(frame)} worksheet={args.worksheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
