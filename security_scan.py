#!/usr/bin/env python3
"""Conservative repository secret scanner used by the v7 release gate."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path
from typing import Iterable


PATTERNS = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "slack_token": re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}

SCANNED_SUFFIXES = {
    ".css", ".csv", ".html", ".ics", ".js", ".json", ".md", ".py",
    ".sh", ".txt", ".yaml", ".yml",
}
SKIPPED_PREFIXES = (".git/", ".venv/", "assets/map/", "outputs/", "data/")


def repository_files(root: Path) -> list[Path]:
    completed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    paths: list[Path] = []
    for relative in completed.stdout.splitlines():
        if relative.startswith(SKIPPED_PREFIXES):
            continue
        path = root / relative
        if path.is_file() and path.suffix.casefold() in SCANNED_SUFFIXES:
            paths.append(path)
    return paths


def scan_files(paths: Iterable[Path], root: Path | None = None) -> list[dict[str, object]]:
    base = (root or Path.cwd()).resolve()
    findings: list[dict[str, object]] = []
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for line_number, line in enumerate(lines, start=1):
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append(
                        {
                            "type": name,
                            "path": str(path.resolve().relative_to(base)),
                            "line": line_number,
                        }
                    )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    root = args.root.resolve()
    findings = scan_files(repository_files(root), root)
    if findings:
        for finding in findings:
            print(f"SECRET_SCAN finding={finding['type']} path={finding['path']} line={finding['line']}")
        return 1
    print(f"SECRET_SCAN PASS files={len(repository_files(root))} findings=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
