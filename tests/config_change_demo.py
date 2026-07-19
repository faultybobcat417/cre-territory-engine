"""Safely demonstrate that a travel-radius configuration change alters recommendations."""

from __future__ import annotations

import tempfile
from pathlib import Path
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import execute_engine, load_config


baseline = execute_engine("config.yaml", write_outputs=False)
with tempfile.TemporaryDirectory() as temp:
    config = load_config("config.yaml")
    old_radius = float(config["max_travel_radius_km"])
    config["max_travel_radius_km"] = 0.45
    path = Path(temp) / "config_radius_5km.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    changed = execute_engine(path, write_outputs=False)

before = set(baseline.recommendations["name"])
after = set(changed.recommendations["name"])
print(f"CONFIG CHANGE: max_travel_radius_km {old_radius:g} -> 0.45")
print("removed=" + " | ".join(sorted(before - after)))
print("added=" + " | ".join(sorted(after - before)))
assert before != after
print("config_change_verified=true")
