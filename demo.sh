#!/bin/sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$PROJECT_DIR"
.venv/bin/python run.py --config config.yaml
.venv/bin/python verify_outputs.py --config config.yaml
.venv/bin/python tests/config_change_demo.py
.venv/bin/python tests/feedback_demo.py
.venv/bin/python validate.py --config config.yaml
echo "Demo artifacts are in outputs/2026-07-18/"
