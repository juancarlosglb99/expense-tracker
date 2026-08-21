#!/usr/bin/env bash
# Full verification gate:
#   pytest -> fresh DB -> migrate -> ingest fixtures -> start API+web ->
#   curl every endpoint with count asserts -> Playwright smoke (5 pages) ->
#   teardown. Exit 0 only if everything held.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

VDIR="$ROOT/.verify-tmp"
export GASTOS_DB="$VDIR/verify.db"
export GASTOS_INBOX="$VDIR/inbox"
export GASTOS_EMAIL=0        # no live IMAP during verify
export GASTOS_WATCHER=1      # watcher is part of the live-update contract

API_PID=""
WEB_PID=""
cleanup() {
  [ -n "$API_PID" ] && kill "$API_PID" 2>/dev/null || true
  [ -n "$WEB_PID" ] && kill "$WEB_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

say() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }

say "0/7 build dashboard bundle"
(cd web && npm run build) >/dev/null
[ -f web/dist/index.html ] || { echo "web/dist missing after build"; exit 1; }

say "0b/7 unit + integration tests"
.venv/bin/pytest -q

say "1/7 fresh DB + migrate"
rm -rf "$VDIR"
mkdir -p "$GASTOS_INBOX"
.venv/bin/python -c "from api.db import open_db; con = open_db(); print('tables:', len(con.execute(\"select name from sqlite_master where type='table'\").fetchall())); con.close()"

say "2/7 seed sample statement data (deterministic — no LLM calls in verify)"
SEED_OUT=$(.venv/bin/python scripts/seed_demo.py)
echo "$SEED_OUT"
echo "$SEED_OUT" | grep -q "transactions: 83" || { echo "expected 83 seeded transactions"; exit 1; }

say "3/7 start API :8000"
.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
for i in $(seq 1 60); do
  curl -sf http://127.0.0.1:8000/api/health >/dev/null 2>&1 && break
  [ "$i" -eq 60 ] && { echo "API never came up"; exit 1; }
  sleep 0.5
done
echo "API up"

say "4/7 dashboard served by the API itself (single port — the daily-use path)"
curl -sf http://127.0.0.1:8000/ | grep -q "<title>Gastos</title>" || { echo "/ does not serve the dashboard"; exit 1; }
curl -sf http://127.0.0.1:8000/transacciones | grep -q "<title>Gastos</title>" || { echo "SPA fallback broken"; exit 1; }
echo "dashboard up on :8000"

say "5/7 curl every endpoint + assert counts"
check() { # check <path> <python-expression over parsed json 'data'>
  local path="$1" expr="$2"
  curl -sf "http://127.0.0.1:8000$path" | CHECK_EXPR="$expr" CHECK_PATH="$path" .venv/bin/python -c "
import json, os, sys
data = json.load(sys.stdin)
expr = os.environ['CHECK_EXPR']
path = os.environ['CHECK_PATH']
assert eval(expr), 'FAILED [' + path + ']: ' + expr + ' -> ' + repr(data)[:200]
print('ok ', path)"
}
check "/api/health" "data['ok'] is True"
check "/api/summary?month=2026-06" "data['total_spend_cents'] == 3164977 and data['total_income_cents'] == 2085000"
check "/api/summary" "data['month'] == '2026-07' and data['total_spend_cents'] == 1284343"
check "/api/transactions?limit=1" "data['total'] == 83"
check "/api/transactions?q=oxxo&limit=100" "data['total'] == 4"
check "/api/categories" "len(data) == 15"
check "/api/categories/monthly?months=12" "len(data['months']) == 12 and len(data['series']) >= 5"
check "/api/rules" "len(data) >= 60"
check "/api/accounts" "len(data) == 2 and {a['bank'] for a in data} == {'santander','amex'}"
check "/api/statements" "len(data['statements']) == 4 and data['gaps'] == []"
check "/api/sync/status" "data['email']['configured'] is False and data['watcher']['running'] is True"
check "/api/analytics" "len(data['months']) == 12 and any(m['month']=='2026-06' and m['spend_cents']==3164977 for m in data['months'])"
check "/api/budgets" "data['month'] == '2026-07' and len(data['items']) >= 10 and data['savings_goal_cents'] is None"

say "6/7 Playwright smoke (5 pages, against the production server on :8000)"
(cd web && E2E_BASE_URL=http://127.0.0.1:8000 npx playwright test)

say "7/7 teardown"
cleanup
trap - EXIT INT TERM
echo
echo "VERIFY OK"
