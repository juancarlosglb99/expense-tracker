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

## LLM-extraction migration (requested 2026-08-21, blocked)

- The request to replace the deterministic parsers with Claude API extraction carries its own
  gate — "Read `.env` for `ANTHROPIC_API_KEY`; if missing, write `BLOCKED.md` and stop" — and the
  key is missing (no `.env` exists; the only ANTHROPIC-named process variable is the harness's
  `ANTHROPIC_BASE_URL` proxy setting, not a credential, and session infrastructure credentials
  would be wrong to adopt into the app anyway). Stopped per the gate with **zero code changes**:
  deleting a verified parser suite and replacing it with extraction code that cannot be executed
  even once (the mandated reconcile→retry→escalate loop needs live API calls, and `inbox/pdf/` is
  also empty so there are no real statements to reconcile) would have destroyed a green build for
  an unverifiable one. Full migration spec preserved in `BLOCKED.md` §1; both requested model IDs
  (`claude-haiku-4-5`, `claude-sonnet-4-6`) verified as current.

## Infra

- **Inbox watcher is a stdlib polling thread** (2 s) instead of watchdog: zero dependencies, works
  on any filesystem, and a two-consecutive-scans size+mtime stability check avoids reading PDFs
  mid-copy. Statement sha256 dedupe makes watcher/upload double-processing a no-op.
- **SQLite connections use `check_same_thread=False`:** each connection is scoped to one request or
  one background worker and never shared concurrently, but FastAPI can run an async endpoint on the
  event loop while its sync dependency ran in the threadpool.
- **Repo bootstrap:** the GitHub repo started completely empty, so `main` was created from the build
  branch's backend checkpoint to serve as a PR base; all work lives on the designated build branch.
