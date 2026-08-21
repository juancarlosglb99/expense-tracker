#!/usr/bin/env bash
# Start API and Vite dashboard (:5173); Ctrl-C stops both. API port comes from
# GASTOS_PORT (env or .env), default 8000.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${GASTOS_PORT:-}" ] && [ -f .env ]; then
  GASTOS_PORT="$(grep -E '^GASTOS_PORT=' .env | tail -1 | cut -d= -f2 | tr -d '[:space:]')" || true
fi
export GASTOS_PORT="${GASTOS_PORT:-8000}"

cleanup() {
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port "$GASTOS_PORT" &
API_PID=$!

(cd web && npm run dev) &
WEB_PID=$!

echo "API http://localhost:$GASTOS_PORT  ·  Dashboard http://localhost:5173"
wait -n "$API_PID" "$WEB_PID"
