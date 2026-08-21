#!/usr/bin/env bash
# Create .venv and install requirements. Prefers uv (which downloads Python 3.12
# by itself when missing); otherwise uses the newest system Python >= 3.11
# (suite certified on 3.11 and 3.12). uv may live in ~/.local/bin — that's
# where install-mac.sh bootstraps it.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"

find_python() {
  for candidate in python3.13 python3.12 python3.11; do
    command -v "$candidate" >/dev/null 2>&1 && { echo "$candidate"; return 0; }
  done
  if command -v python3 >/dev/null 2>&1 \
    && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    echo python3
    return 0
  fi
  return 1
}

if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.12 .venv
  else
    PYBIN="$(find_python)" || { echo "ERROR: no Python >= 3.11 and no uv found" >&2; exit 1; }
    "$PYBIN" -m venv .venv
  fi
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python .venv/bin/python -q -r requirements.txt
else
  .venv/bin/pip install -q --upgrade pip >/dev/null 2>&1 || true
  .venv/bin/pip install -q -r requirements.txt
fi
echo "python env ready: $(.venv/bin/python --version)"
