#!/usr/bin/env python3
"""Validate a run-health receipt and fail loudly on required-source failures."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def failures(payload: dict) -> list[str]:
    result = []
    for source in payload.get("sources", []):
        if bool(source.get("required", True)) and str(source.get("status", "")).casefold() not in {"accepted", "ok", "reused_verified_snapshot"}:
            result.append(f"{source.get('name', 'unknown')}={source.get('status', 'missing_status')}")
    for warning in payload.get("fatal_warnings", []):
        result.append(str(warning))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.path.read_text(encoding="utf-8"))
    problems = failures(payload)
    print(json.dumps({"status": "FAILED" if problems else "HEALTHY", "problems": problems, "storage": payload.get("storage", {})}, indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
