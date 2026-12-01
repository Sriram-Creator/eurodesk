#!/usr/bin/env bash
# Install the desk into .venv on first run, then open it.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [[ ! -x .venv/bin/python ]]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -q -e ".[dev]"
exec .venv/bin/eurodesk
