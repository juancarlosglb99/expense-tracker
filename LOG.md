# Gastos — Log

One line per completed task: timestamp | task | verification command | result.
- 2026-08-21T16:18:33Z | task 1 scaffold | `make -n test && ls -d inbox/pdf data migrations api ingest web tests/fixtures` | OK (Makefile parses, all folders+files present)
- 2026-08-21T16:20:25Z | task 2 python env + FastAPI hello + migrations | `make test` | OK (4 passed: schema, idempotent migrate, CHECK constraint, /api/health)
- 2026-08-21T16:25:53Z | task 3 santander parser + fixtures | `.venv/bin/pytest tests/test_santander.py -q` | OK (5 passed; June+July reconcile to the cent, multipage + wraps covered)
- 2026-08-21T16:29:09Z | task 4 amex parser + fixtures | `.venv/bin/pytest tests/test_amex.py -q` | OK (5 passed; cent-exact both cycles, mid-section page-break truncation trap covered, signs verified)
- 2026-08-21T16:31:05Z | task 5 detection + sha256 dedupe + ingest CLI | `pytest tests/test_detect_ingest.py -q; python -m ingest.cli <dir>` | OK (11 passed; CLI imported 83 rows, re-run all duplicates, empty inbox exit 0)
- 2026-08-21T16:31:29Z | task 6 real PDFs | `make ingest` | OK (inbox/pdf empty -> documented no-op; reconciliation gate makes real path re-runnable)
- 2026-08-21T16:34:58Z | task 7 categories + rules + engine + backfill | `pytest tests/test_categorize.py -q` | OK (29 passed; 14 categories, 112 seed rules, priority collisions covered, backfill works)
- 2026-08-21T16:36:39Z | task 8 internal transfers + spend exclusion | `pytest tests/test_transfers.py -q` | OK (5 passed; both legs flagged, pairing catches rule-missed wording, June spend $27,532.05 excludes payment)
- 2026-08-21T16:41:30Z | task 9 API endpoints | `pytest tests/test_api.py -q` | OK (10 passed; summary/transactions/categories/rules/accounts/statements/import/sync-status + PATCH category + rule-from-merchant)
- 2026-08-21T16:43:03Z | task 10 inbox watcher | `pytest tests/test_watcher.py -q` | OK (1 passed; drop->ingest, renamed duplicate no-op, second statement picked up, clean stop)
- 2026-08-21T16:47:04Z | task 11 IMAP ingestor | `pytest tests/test_emails.py -q` | OK (15 passed; 8 eml fixtures, cursor never rescans, email->PDF merge + PDF->email skip, BLOCKED.md written for missing creds)
- 2026-08-21T16:52:50Z | task 12 web scaffold + api client + polling + nav | `npm run build; curl :5173 & :5173/api/health` | OK (build green, title Gastos served, /api proxied)
- 2026-08-21T16:56:06Z | task 13 Hoy page | `playwright render check: total $12,843.43, 20 rows, screenshot` | OK (matches hand-computed fixture spend; charts deterministic)
- 2026-08-21T16:58:47Z | task 14 Transacciones page | `playwright: 83 rows, search->4 OXXO, inline edit + rule offer, persists after reload` | OK
- 2026-08-21T17:00:27Z | task 15 Categorias page | `playwright: stacked chart rendered, 112 rules, create+delete rule via editor` | OK
- 2026-08-21T17:02:37Z | task 16 Cuentas page | `playwright: both cards render, gap chips 'falta julio/agosto 2026' on synthetic hole` | OK
- 2026-08-21T17:04:08Z | task 17 Importar page | `playwright: upload->imported AMEX·30, re-upload->duplicate, email card not-configured steps, watcher observando` | OK
- 2026-08-21T17:05:49Z | task 18 playwright smoke | `npx playwright test` | OK (6 passed 8.3s: 5 pages render, non-zero total, inline edit persists after reload, duplicate upload)
- 2026-08-21T17:08:04Z | task 19 make verify | `make verify; echo $?` | OK (exit 0: 85 pytest + fresh DB + 4 ingests + 11 endpoint asserts + 6 playwright + teardown)
- 2026-08-21T17:09:46Z | task 20 README + DECISIONS tidy + DONE | `make verify -> VERIFY OK exit 0; git ls-files secrets check` | OK (all 20 tasks checked, DONE created)
- 2026-08-21T17:54:01Z | LLM-extraction migration | `.env check: ANTHROPIC_API_KEY absent; inbox/pdf empty` | BLOCKED per instruction's gate (BLOCKED.md §1 updated with unblock steps + full spec; no code changed; make test still green)
- 2026-08-21T18:15:31Z | migration: CLI LLM extraction | `pytest -q (80 passed, real-pdf skip); live ingest 4/4 reconciled via claude haiku; make verify exit 0` | OK (regex parsers deleted, ladder+cache in place)
- 2026-08-21T18:40:08Z | zero-terminal packaging | `pytest 85 passed; install-mac.sh --check OK; chromium loads :8000 dashboard+deep links; make verify exit 0 (prod server)` | OK (launchd exec itself is macOS-only -> BLOCKED.md §0)
- 2026-08-21T20:11:39Z | mac install fix: python toolchain ladder | `suite green under py3.11 (85 passed); setup ladder test with only python3 on PATH -> venv OK; --check green on fresh clone` | OK (accepts python>=3.11 or self-installs uv)
- 2026-08-21T20:18:52Z | port collision fix | `sourced-lib tests: impostor-200 rejected, live gastos reused, busy port skipped->8642, .env pin wins; --check green` | OK (GASTOS_PORT + strict health identity)
- 2026-08-21T20:24:16Z | installer self-healing ports | `lib tests: curl probe busy/free/impostor correct, candidate order + .env pin correct; --check + --status green` | OK (try-each-port loop, install.log, --status, stale app cleanup, no /dev/tcp)
- 2026-08-21T20:27:52Z | bash 3.2 unbound-variable fix | `user's install.log: died at 'intentando puerto $p…' line; lint sweep + --check lint added` | OK
