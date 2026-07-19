#!/usr/bin/env bash
set -euo pipefail

PYTHON="${CRE_ENGINE_PYTHON:-.venv/bin/python}"
CONFIG="${1:-config_v5.yaml}"

"$PYTHON" refresh_sources.py --config "$CONFIG"
"$PYTHON" run.py --config "$CONFIG"
"$PYTHON" verify_outputs.py --config "$CONFIG"
"$PYTHON" morning_note.py --config "$CONFIG"
"$PYTHON" daily_update.py --config "$CONFIG"
RUN_DATE=$("$PYTHON" -c 'import sys; from engine import load_config; print(load_config(sys.argv[1])["date"])' "$CONFIG")
"$PYTHON" health.py "outputs/$RUN_DATE/run_health.json"
