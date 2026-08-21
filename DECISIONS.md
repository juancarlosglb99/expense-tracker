# Gastos — Decisions

Ambiguities resolved autonomously during the build (all 2026-08-21).

## Reuse / parsers

- **`~/hilo` does not exist in this environment.** Parsers were written from scratch, deliberately
  encoding hilo's three known bugs as first-class regression tests: AMEX statements truncating
  across page breaks (section state persists across pages; continuation pages carry no banner or
  header), Santander statements being misidentified as other banks (detection reads only the issuer
  header block of page 1 — movement text like "PAGO TDC AMERICAN EXPRESS" is never trusted, and
  filenames never are), and the income sign convention (expenses negative; income, deposits and
  received payments positive).
- **Fixture strategy.** Ground truth lives in `tests/fixtures/statements_data.py` (signed cents);
  `make_pdfs.py` renders realistic PDFs from it with fpdf2 (committed). Tests parse those PDFs
  through the real pdfplumber path and assert row-by-row equality plus to-the-cent reconciliation
  against the printed period totals. Control totals are also hand-computed literals pinned in tests
  so a shared generator+parser bug cannot self-confirm.
- **Positional extraction.** Santander's DEPOSITOS/RETIROS/SALDO columns are disambiguated by
  x-distance to the column-header centers from pdfplumber word geometry. Folio tokens are excluded
  from descriptions by column position, not pattern (descriptions legally contain digit runs like
  "ATM 4402"). All money math is integer cents; floats exist only in the `amount REAL` column the
  fixed schema prescribes.
- **Real PDFs.** `inbox/pdf/` was empty, so task 6 is a verified no-op. The real path is: drop PDFs,
  run `make ingest` (or let the watcher see them). Any statement that fails cent-exact
  reconciliation is rejected with the exact difference — template drift is a localized regex fix in
  `ingest/santander.py` / `ingest/amex.py`, re-run until exact.

## Data / dedupe

- **PDF↔email dedupe is symmetric.** Spec'd direction: email row later confirmed by a PDF is
  upgraded in place (statement attached, source→pdf, PDF date/description authoritative, manual
  category preserved). Reverse guard added: an email arriving after the statement already imported
  that movement (±2 days, same account+amount) is skipped — cursor replays and late notifications
  can never double count.
- **Uncategorized rows** get the real `Sin categoría` category id (not NULL), so counts and filters
  are plain queries. Rule changes (create/update/rule-from-merchant) re-match only rows still in
  Sin categoría — manual categorizations are never clobbered.
- **Internal transfers.** Seed rules flag both legs by pattern; a pairing detector additionally
  matches opposite-sign equal-amount rows across accounts within ±3 days when either leg carries a
  transfer hint, flagging both. Spend and income aggregations always exclude
  `Transferencia interna`.

## API / dashboard

- **Money over the wire is integer cents** (`*_cents`); the UI formats `$12,345.67`.
- **Summary month resolution:** explicit `?month=` wins; otherwise current CDMX month, falling back
  to the latest month with data when the current one is empty (monthly PDFs always lag; a dashboard
  showing $0.00 on the 1st is useless). The response says what it resolved.
- **Accounts show "flujo neto registrado"**, not a balance: the schema stores no statement balances
  and a balance derived from partial history would be a lie. Labeled honestly in the UI.
- **Polling, not SSE** (spec allows either): stateless, no reconnect logic, and the `usePoll` hook
  only commits state when the payload changes. 3 s interval + 2 s watcher scan keeps any ingest
  visible well inside the 5 s budget. Dark-only UI per spec default; React Router; Recharts.
- **Gmail IMAP is strictly read-only:** mailbox selected `readonly=True`, fetches use `BODY.PEEK[]`
  (not even \Seen changes). Gmail's `UID N:*` quirk is filtered by requiring uid > cursor. Email
  templates are encoded as one regex per notification type in `ingest/emails.py` — a real-template
  drift is a 5-minute fix validated by `tests/test_emails.py`.

## LLM-extraction migration (2026-08-21, executed)

- The earlier SDK/API-key variant of this request stopped at its own credential gate; the revised
  instruction routes extraction through the **local Claude Code CLI** (`claude -p … --output-format
  json`), no SDK and no API key, gated only on `claude` being on PATH (it is, v2.1.238, and a live
  probe succeeded) — so the migration executed. Regex parsers (`santander.py`, `amex.py`,
  `detect.py`, `pdftext.py`, email PATTERNS) and their synthetic-fixture tests are deleted;
  `ingest/llm.py` owns extraction with the mandated ladder (haiku → haiku with the exact cent
  discrepancy appended → sonnet → refuse and log the diff) and the `extractions(sha256 PRIMARY
  KEY, model, json, created_at)` cache, so no input is processed twice per database.
- **`--max-turns 3` for PDFs, not the requested 1:** reading a PDF is a Read-tool round-trip
  (assistant → tool → assistant); probed empirically, a 1-turn call dies with `error_max_turns`
  before producing any result. Email batches (≤20, text inline, no tool) keep `--max-turns 1`.
- **Live validation:** all four sample statements extracted and reconciled to the cent on haiku's
  FIRST attempt (~$0.03, ~25 s each); re-ingest is a 79 ms duplicate no-op with zero CLI calls.
  The LLM categorization pass over Sin categoría rows ran live and returned null for all three
  ambiguous merchants (ATM cash withdrawals, a rent SPEI) — conservative by design; nulls stay
  Sin categoría for the one-click UI flow.
- **`make verify` stays deterministic and CLI-free:** it seeds the sample statements' ground-truth
  rows via `scripts/seed_demo.py` (statement sha256 = the real sha of the matching sample PDF, so
  the Playwright duplicate-upload test short-circuits before any extraction). Live extraction is
  covered by `tests/test_real_pdfs.py` (skips until `inbox/pdf/` has real statements) and was
  proven manually end-to-end. Unit tests mock `subprocess.run` for the validation/ladder contract;
  integration tests mock at the `run_claude` seam with ground truth from `statements_data.py`.
- The sample PDFs + generator stay in `tests/fixtures/` as demo/seed assets (drop one into
  `inbox/pdf/` to watch the live pipeline work); `pdfplumber` left the runtime dependencies.
- Bugfix surfaced by the new tests: `ReconciliationError` now subclasses `ParseError` so a
  refused import surfaces as an error result instead of an unhandled exception (latent since v1 —
  the old parsers' tests never exercised a reconciliation failure through the pipeline).

## Zero-terminal macOS packaging (2026-08-21)

- **Single port in production:** `make build` produces `web/dist`; a catch-all route on the API
  serves it at `/` (real files as-is, everything else falls back to `index.html` for React
  Router; `/api/*` always wins and unknown API paths stay JSON 404; path traversal resolves back
  inside dist). Vite (:5173) remains dev-only; `make verify` now runs its curls and the Playwright
  smoke against the production server on :8000 — the exact path Gastos.app uses.
- **Inbox default moved to `~/Documents/Gastos/inbox`** (configurable via `GASTOS_INBOX` in
  `.env`, `~` expands, created automatically on first access) so daily use never touches the repo.
- **`scripts/install-mac.sh`** builds, renders `~/Library/LaunchAgents/lat.gastos.plist`
  (RunAtLoad + KeepAlive, logs under `data/`, and `EnvironmentVariables.PATH` = the installing
  user's `$PATH` so the launchd agent finds the `claude` CLI), loads it via `launchctl bootstrap`
  (with `load -w` fallback), waits for `/api/health`, compiles `/Applications/Gastos.app` with
  `osacompile` (`open location "http://localhost:8000"`; falls back to `~/Applications` when
  `/Applications` isn't writable) and opens it. Idempotent — re-run after `git pull`.
- **This build ran in a Linux container, so the macOS-only half could not be executed here.**
  Everything executable was executed: the full serving path was proven live in a real Chromium
  (dashboard with data at `http://localhost:8000`, SPA deep links), and the installer has a
  portable `--check` self-test (run here, green) that renders the plist and validates it with
  `plistlib` (label, KeepAlive, PATH present) plus the app script. On Linux the installer refuses
  with a clear message instead of half-installing. The one step left for the Mac —
  `./scripts/install-mac.sh` — self-verifies: it waits for health, prints the agent state, and
  opens the app (see BLOCKED.md).

## Analytics & budgets (2026-08-21)

- New pages Análisis (12-month spend vs income, diverging net-savings bars, cumulative month
  pace vs previous, top merchants with range selector, weekday averages, largest expenses) and
  Presupuesto (per-category monthly limits with status-colored progress + run-rate projection
  markers, one-click "prom. 3m" suggestions from real averages, monthly savings goal). Backed by
  /api/analytics, /api/budgets, PUT /api/budgets/{id}, PUT /api/settings/savings-goal; budgets +
  settings tables from migration 004. Chart palette validated with the dataviz six-checks script
  against the dark surface (#3b82f6 gasto / #d97706 acento / #059669 ingreso / #f43f5e negativo,
  fixed order; the one CVD WARN pair never co-occurs and every multi-series chart carries a
  legend + labels). Status colors always ship with a % text label.
- Extraction hardening from the user's real statements: --max-turns 16 (multi-page PDFs need
  several paginated Read round-trips) — validated 5/5 real statements reconciling to the cent —
  and migration 004's real-world rules (AMEX payment legs, ABONO TRANSFERENCIA income, Efectivo).

## Infra

- **Inbox watcher is a stdlib polling thread** (2 s) instead of watchdog: zero dependencies, works
  on any filesystem, and a two-consecutive-scans size+mtime stability check avoids reading PDFs
  mid-copy. Statement sha256 dedupe makes watcher/upload double-processing a no-op.
- **SQLite connections use `check_same_thread=False`:** each connection is scoped to one request or
  one background worker and never shared concurrently, but FastAPI can run an async endpoint on the
  event loop while its sync dependency ran in the threadpool.
- **Repo bootstrap:** the GitHub repo started completely empty, so `main` was created from the build
  branch's backend checkpoint to serve as a PR base; all work lives on the designated build branch.
