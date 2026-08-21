# Gastos — Progress

Single source of truth. One task per iteration, in order. Verify before checking.

- [x] 1. Scaffold repo: git init, .gitignore, Makefile, .env.example, README stub, folders (inbox/pdf, data, migrations, api, ingest, web, tests/fixtures)
- [x] 2. Python env, FastAPI hello, migration runner, migration 001 with full schema, make test green with one trivial test
- [x] 3. Check ~/hilo; port or write Santander PDF parser; fixtures; to-the-cent reconciliation test
- [x] 4. Port or write AMEX PDF parser; fixtures; to-the-cent reconciliation test (watch for truncation on long statements)
- [x] 5. Bank detection from PDF content; statement sha256 dedupe; ingest CLI (`make ingest`) over inbox/pdf
- [x] 6. Run ingest on real PDFs in inbox/pdf if any; reconcile each to printed totals; fix until exact
- [x] 7. Categories + 60 seed rules + rule engine; backfill; tests
- [x] 8. Internal transfer detection (Santander → AMEX payment) and exclusion from spend
- [x] 9. API endpoints: /api/summary, /api/transactions (filters), /api/categories, /api/rules, /api/accounts, /api/statements, /api/import (upload), /api/sync/status; PATCH category; POST rule-from-merchant
- [x] 10. Filesystem watcher on inbox/pdf auto-ingests
- [x] 11. IMAP ingestor: fixtures (.eml x4 per bank), parsers, cursor, PDF-vs-email dedupe merge, background poller; BLOCKED.md if no creds
- [x] 12. Vite+React+TS+Tailwind scaffold, API client, 3 s polling hook, layout/nav
- [x] 13. Page: Hoy / Este mes
- [x] 14. Page: Transacciones with inline category edit
- [x] 15. Page: Categorías with 12-month stacked chart and rule editor
- [x] 16. Page: Cuentas with statement coverage gaps
- [x] 17. Page: Importar with drag-and-drop and email sync status
- [x] 18. Playwright smoke for 5 pages
- [x] 19. make verify end to end, fix everything it surfaces
- [x] 20. README final, DECISIONS.md tidy, final commit, create DONE

## Migration: CLI-based LLM extraction (2026-08-21, post-DONE follow-up)

- [x] M1. Gate: `claude` on PATH (v2.1.238) + live `-p` probe OK
- [x] M2. `ingest/llm.py` (subprocess wrapper, JSON validation, haiku→haiku+diff→sonnet ladder), migration 003 `extractions` cache
- [x] M3. Pipeline/emails rewired (import_statement split, batched email extraction ≤20, LLM categorize pass in CLI)
- [x] M4. Regex parsers + synthetic-fixture tests deleted; replaced with mocked-subprocess unit tests, mocked-seam integration tests, and real-PDF reconciliation tests (skip while inbox/pdf is empty)
- [x] M5. Live proof: 4/4 sample statements reconciled to the cent via real CLI (haiku first attempt); re-ingest pure no-op
- [x] M6. `make ingest` (inbox empty → no-op) + `make verify` exit 0 (80 pytest + seeded data + 11 endpoint asserts + 6 Playwright)

## Zero-terminal macOS packaging (2026-08-21, post-DONE follow-up)

- [x] Z1. `make build` + API serves web/dist at / on :8000 (SPA fallback, /api precedence, traversal-safe); 5 new tests
- [x] Z2. `GASTOS_INBOX` configurable, default `~/Documents/Gastos/inbox`, auto-created
- [x] Z3. `scripts/install-mac.sh` (launchd agent lat.gastos with KeepAlive + user PATH, Gastos.app via osacompile, self-verifying) + portable `--check`
- [x] Z4. Verification in this Linux container: `--check` green; dashboard live in Chromium at :8000 with data + deep links; `make verify` exit 0 now against the production server (85 pytest)
- [ ] Z5. HUMAN (macOS): run `./scripts/install-mac.sh` once — script self-confirms agent + app (see BLOCKED.md §0)

## Real data + analytics (2026-08-21, post-DONE follow-up)

- [x] R1. Real statements: --max-turns 16 fix; 5/5 uploaded statements reconciled to the cent live (52/59/77/9/14 txns)
- [x] R2. Migration 004: real-world rules (AMEX payment legs -> Transferencia interna, ABONO TRANSFERENCIA -> Ingresos, Efectivo category); auto-backfill on migrate; LLM pass categorized 74/80 real merchants
- [x] R3. Análisis page (6 charts + KPIs) and Presupuesto page (category budgets + savings goal), palette validated vs dark surface
- [x] R4. /api/analytics + /api/budgets + settings; 93 pytest green; make verify exit 0 (8 e2e)
