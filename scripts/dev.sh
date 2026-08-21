#!/usr/bin/env bash
# Start API (:8000) and Vite dashboard (:5173); Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."

cleanup() {
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

(cd web && npm run dev) &
WEB_PID=$!

echo "API http://localhost:8000  ·  Dashboard http://localhost:5173"
wait -n "$API_PID" "$WEB_PID"
