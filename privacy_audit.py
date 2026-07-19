#!/usr/bin/env python3
"""Fail if outputs expose known person-field columns or person-name patterns."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


FORBIDDEN_COLUMNS = {"client name", "applicant", "builder_name", "business phone ext.", "personal_name"}
PERSON_PATTERNS = [
    re.compile(r"\b(?:mr|mrs|ms|miss|dr)\.?\s+", re.I),
    re.compile(r"\b[A-Z][A-Z'-]+,\s*[A-Z][a-z'-]+\b"),
    re.compile(r"\b(?:law office of|dentistry of|clinic of)\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b", re.I),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    problems = []
    scanned = 0
    for path in sorted(args.output_dir.rglob("*.csv")):
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        scanned += len(frame)
        forbidden = sorted(FORBIDDEN_COLUMNS.intersection({column.casefold() for column in frame.columns}))
        if forbidden:
            problems.append(f"{path}: forbidden person-source columns {forbidden}")
        for column in frame.columns:
            if column.casefold() not in {"name", "company_name", "business", "business_name"}:
                continue
            for value in frame[column].astype(str):
                if any(pattern.search(value) for pattern in PERSON_PATTERNS):
                    problems.append(f"{path}:{column}: person-name pattern {value!r}")
    if problems:
        raise AssertionError("; ".join(problems[:20]))
    print(f"PIPEDA OUTPUT AUDIT PASSED files={len(list(args.output_dir.rglob('*.csv')))} rows={scanned} person_patterns=0 forbidden_columns=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
