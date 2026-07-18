"""Print a receipt proving populated previous-visit and business exclusions are respected."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import execute_engine, load_config


baseline = execute_engine("config.yaml", write_outputs=False)
names = baseline.recommendations["name"].tolist()
previous = names[0]
excluded = names[1]
with tempfile.TemporaryDirectory() as temp:
    config = load_config("config.yaml")
    config["previously_visited"] = [previous]
    config["excluded_businesses"] = [excluded]
    config_path = Path(temp) / "config.yaml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    changed = execute_engine(config_path, write_outputs=False)

after = set(changed.recommendations["name"])
print(f"previously_visited_test={previous} present_after={str(previous in after).lower()}")
print(f"excluded_business_test={excluded} present_after={str(excluded in after).lower()}")
print("before=" + " | ".join(names))
print("after=" + " | ".join(changed.recommendations["name"].tolist()))
assert previous not in after and excluded not in after
print("exclusions_verified=true")
