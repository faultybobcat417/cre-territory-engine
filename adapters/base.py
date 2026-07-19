"""Shared, auditable contract for municipality source adapters."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


NORMALIZED_COLUMNS = [
    "municipal_id",
    "municipality",
    "record_type",
    "business_name",
    "canonical_category",
    "address",
    "postal_code",
    "status",
    "event_date",
    "expiry_date",
    "description",
    "lat",
    "lon",
    "source_dataset",
    "source_url",
    "source_terms_url",
    "source_modified_at",
    "fetched_at",
    "source_reliability",
    "privacy_status",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class AdapterResult:
    municipality: str
    snapshot_path: Path
    receipt_path: Path
    rows: int
    source_status: str


class MunicipalityAdapter(ABC):
    """Contract: fetch, normalize, write a dated immutable snapshot and receipt."""

    municipality: str
    adapter_name: str

    @abstractmethod
    def fetch_normalized(self, snapshot_date: str) -> tuple[pd.DataFrame, dict[str, Any]]:
        """Return normalized records and source-attempt evidence."""

    def run(self, snapshot_date: str, output_dir: Path) -> AdapterResult:
        target_dir = output_dir / self.municipality.casefold().replace(" ", "_") / snapshot_date
        target_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = target_dir / "municipal.csv"
        receipt_path = target_dir / "receipt.json"
        if snapshot_path.exists():
            if not receipt_path.exists():
                raise RuntimeError(f"immutable snapshot is missing its receipt: {snapshot_path}")
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if receipt.get("snapshot_sha256") != sha256(snapshot_path):
                raise RuntimeError(f"immutable snapshot hash mismatch: {snapshot_path}")
            return AdapterResult(
                self.municipality,
                snapshot_path,
                receipt_path,
                int(receipt.get("rows", 0)),
                "reused_verified_snapshot",
            )
        frame, source_receipt = self.fetch_normalized(snapshot_date)
        missing = sorted(set(NORMALIZED_COLUMNS).difference(frame.columns))
        if missing:
            raise RuntimeError(f"{self.adapter_name} omitted normalized columns: {missing}")
        frame = frame[NORMALIZED_COLUMNS].copy()
        if frame.empty:
            raise RuntimeError(f"{self.adapter_name} returned zero accepted records")
        if frame["municipal_id"].astype(str).duplicated().any():
            raise RuntimeError(f"{self.adapter_name} produced duplicate municipal_id values")
        if set(frame["municipality"].astype(str)) != {self.municipality}:
            raise RuntimeError(f"{self.adapter_name} emitted a mismatched municipality")
        frame.sort_values("municipal_id").to_csv(snapshot_path, index=False, lineterminator="\n")
        receipt = {
            "adapter": self.adapter_name,
            "municipality": self.municipality,
            "snapshot_date": snapshot_date,
            "status": "accepted",
            "rows": int(len(frame)),
            "record_types": {
                str(key): int(value)
                for key, value in frame["record_type"].value_counts().sort_index().items()
            },
            "privacy_status": {
                str(key): int(value)
                for key, value in frame["privacy_status"].value_counts().sort_index().items()
            },
            "snapshot_path": str(snapshot_path),
            "snapshot_sha256": sha256(snapshot_path),
            "source": source_receipt,
        }
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return AdapterResult(self.municipality, snapshot_path, receipt_path, len(frame), "accepted")
