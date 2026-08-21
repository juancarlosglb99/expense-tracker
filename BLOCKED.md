# Blocked — human action needed

## 1. LLM-extraction migration (STOPPED at its gate — 2026-08-21)

Requested change: replace the deterministic PDF/email parsers in `ingest/` with Claude API
extraction. Its first instruction — "Read `.env` for `ANTHROPIC_API_KEY`; if missing, write
`BLOCKED.md` and stop" — fired: **there is no `.env` and no `ANTHROPIC_API_KEY` anywhere in this
environment** (only the harness's `ANTHROPIC_BASE_URL` proxy setting exists, which is not a
credential). No code was changed; the deterministic parsers and their tests remain in place and
green until the migration can actually run and be validated.

To unblock, do BOTH:

1. **API key** — https://console.anthropic.com → API Keys → create key, then in the repo root:
   ```
   cp .env.example .env   # if you have not already
   echo 'ANTHROPIC_API_KEY=sk-ant-...' >> .env
   ```
2. **Real statements** — drop your actual Santander and AMEX PDFs into `inbox/pdf/`. The migration
   deletes the synthetic-fixture tests and validates against real PDFs only ("run make ingest on
   the real statements until every one reconciles") — with an empty inbox there is nothing to
   reconcile against and every replacement test would skip, i.e. the rewrite would be unverifiable.

Then re-run the build loop and the migration below executes.

**Privacy note:** once this runs, statement PDFs and bank alert emails (full transaction detail)
will be sent to the Anthropic API under your key.

### Migration spec (execute exactly this when unblocked)

- New `ingest/llm_extract.py` using the official Anthropic Python SDK (`anthropic`), reading the
  key from `.env`. PDF sent as a base64 `document` content block; JSON-only response with schema:
  `{"bank": "santander"|"amex", "last4": str, "period_start": date, "period_end": date,
  "printed_totals": {"cargos": float, "abonos": float}, "transactions": [{"date", "description",
  "amount"}]}`. Sign convention unchanged (expenses negative).
- Validation: sum(negatives) must equal printed `cargos` and sum(positives) printed `abonos`,
  to the cent. Mismatch → retry once on `claude-haiku-4-5` with the exact discrepancy quoted in
  the prompt → still off → retry on `claude-sonnet-4-6` → still off → refuse the import and log
  the diff (both model IDs verified current).
- Migration `003_extractions.sql`: `extractions(sha256 TEXT PRIMARY KEY, model TEXT, json TEXT,
  created_at TEXT DEFAULT (datetime('now')))`; consulted before any API call so no PDF is ever
  sent twice.
- Same approach for `.eml` parsing, batched up to 20 emails per call.
- Keep the rule-based categorizer; add an LLM pass over `Sin categoría` rows that assigns a
  category AND inserts a `category_rules` row for the merchant.
- Delete `ingest/santander.py`, `ingest/amex.py`, the regex email patterns, and the
  synthetic-fixture tests; replace with tests over real PDFs in `inbox/pdf/` (skip when empty)
  asserting reconciliation. Then `make ingest` until every real statement reconciles,
  `make verify`, commit.

## 2. Gmail IMAP credentials (email sync inactive)

Everything about email sync is built and tested against `tests/fixtures/emails/*.eml`,
but live polling stays off until credentials exist. To activate it:

1. Open https://myaccount.google.com → **Security**.
2. Make sure **2-Step Verification** is ON (app passwords require it).
3. Go to **2-Step Verification → App passwords** (or search "App passwords").
4. Create one named **Gastos** and copy the 16-character password.
5. In the repo root: `cp .env.example .env` (if you have not already), then set:
   ```
   GMAIL_USER=tu_correo@gmail.com
   GMAIL_APP_PASSWORD=el_password_de_16_caracteres
   GMAIL_LABEL=INBOX
   ```
6. Restart `make dev`. The Importar page shows the sync status; the poller runs
   every 60 s, is strictly read-only (never deletes, moves, or marks emails),
   and resumes from the stored UID cursor.
