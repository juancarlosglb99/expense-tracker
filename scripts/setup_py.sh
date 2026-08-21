#!/usr/bin/env bash
# Create .venv (Python 3.12) and install requirements. Prefers uv, falls back to venv+pip.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.12 .venv
  else
    python3.12 -m venv .venv
  fi
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python .venv/bin/python -q -r requirements.txt
else
  .venv/bin/pip install -q -r requirements.txt
fi
echo "python env ready: $(.venv/bin/python --version)"
