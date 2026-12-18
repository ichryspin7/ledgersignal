#!/usr/bin/env bash
# One-command local development once .venv and dependencies have been installed.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON=".venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "Create .venv and install requirements first (see README)." >&2
  exit 1
fi
"$PYTHON" -m ledgersignal.seed
"$PYTHON" -m uvicorn ledgersignal.api:app --host 127.0.0.1 --port 8000 &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true' EXIT
"$PYTHON" -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
