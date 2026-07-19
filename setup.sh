#!/bin/sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SYSTEM_PYTHON=$(command -v python3 || true)
BUNDLED_PYTHON="${CODEX_PRIMARY_PYTHON:-$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3}"
if [ -x "$PROJECT_DIR/.venv/bin/python" ]; then
  PYTHON="$PROJECT_DIR/.venv/bin/python"
elif [ -x "$BUNDLED_PYTHON" ]; then
  # Prefer the tested Codex Python 3.12 runtime over newer host interpreters
  # that may not have wheels for the pinned scientific stack.
  PYTHON="$BUNDLED_PYTHON"
elif [ -n "$SYSTEM_PYTHON" ] && "$SYSTEM_PYTHON" -c 'import sys; raise SystemExit(not ((3, 11) <= sys.version_info[:2] < (3, 14)))'; then
  PYTHON="$SYSTEM_PYTHON"
else
  echo "Python 3.11–3.13 was not found. Install it or run this project inside Codex." >&2
  exit 1
fi

if [ ! -x "$PROJECT_DIR/.venv/bin/python" ]; then
  "$PYTHON" -m venv "$PROJECT_DIR/.venv"
fi
"$PROJECT_DIR/.venv/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"

CODEX_NODE_MODULES="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
if [ ! -d "$PROJECT_DIR/node_modules/@oai/artifact-tool" ]; then
  if [ ! -d "$CODEX_NODE_MODULES/@oai/artifact-tool" ]; then
    echo "The bundled spreadsheet runtime is unavailable. Run setup from the Codex desktop workspace." >&2
    exit 1
  fi
  ln -s "$CODEX_NODE_MODULES" "$PROJECT_DIR/node_modules"
fi

"$PROJECT_DIR/.venv/bin/python" -c 'import pandas,numpy,requests,folium,yaml,sklearn; print("setup verified: imports-ok")'
