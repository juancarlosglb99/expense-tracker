# Gastos — Progress

Single source of truth. One task per iteration, in order. Verify before checking.

- [x] 1. Scaffold repo: git init, .gitignore, Makefile, .env.example, README stub, folders (inbox/pdf, data, migrations, api, ingest, web, tests/fixtures)
- [x] 2. Python env, FastAPI hello, migration runner, migration 001 with full schema, make test green with one trivial test
- [x] 3. Check ~/hilo; port or write Santander PDF parser; fixtures; to-the-cent reconciliation test
- [ ] 4. Port or write AMEX PDF parser; fixtures; to-the-cent reconciliation test (watch for truncation on long statements)
- [ ] 5. Bank detection from PDF content; statement sha256 dedupe; ingest CLI (`make ingest`) over inbox/pdf
- [ ] 6. Run ingest on real PDFs in inbox/pdf if any; reconcile each to printed totals; fix until exact
- [ ] 7. Categories + 60 seed rules + rule engine; backfill; tests
- [ ] 8. Internal transfer detection (Santander → AMEX payment) and exclusion from spend
- [ ] 9. API endpoints: /api/summary, /api/transactions (filters), /api/categories, /api/rules, /api/accounts, /api/statements, /api/import (upload), /api/sync/status; PATCH category; POST rule-from-merchant
- [ ] 10. Filesystem watcher on inbox/pdf auto-ingests
- [ ] 11. IMAP ingestor: fixtures (.eml x4 per bank), parsers, cursor, PDF-vs-email dedupe merge, background poller; BLOCKED.md if no creds
- [ ] 12. Vite+React+TS+Tailwind scaffold, API client, 3 s polling hook, layout/nav
- [ ] 13. Page: Hoy / Este mes
- [ ] 14. Page: Transacciones with inline category edit
- [ ] 15. Page: Categorías with 12-month stacked chart and rule editor
- [ ] 16. Page: Cuentas with statement coverage gaps
- [ ] 17. Page: Importar with drag-and-drop and email sync status
- [ ] 18. Playwright smoke for 5 pages
- [ ] 19. make verify end to end, fix everything it surfaces
- [ ] 20. README final, DECISIONS.md tidy, final commit, create DONE
