# Blocked — human action needed

## 0. Run the installer once on the Mac

This session runs in a Linux container, so the launchd/App half of the zero-terminal setup
could only be validated, not executed (`install-mac.sh --check` green here; the served
dashboard proven live in Chromium at http://localhost:8000). On the Mac, run:

```sh
./scripts/install-mac.sh
```

The script is self-verifying: it builds, loads the `lat.gastos` agent (login + KeepAlive,
with your PATH so `claude` is found), waits for `/api/health`, prints the agent state, creates
Gastos.app and opens the dashboard. If anything fails it points at `data/agent.err.log`.

## 1. Real statements wanted (live-path validation pending real templates)

The LLM-extraction migration is DONE and validated live against the sample
statements (4/4 reconciled to the cent on haiku's first attempt). What remains
outside my reach: your actual Santander/AMEX PDFs. Drop them into `inbox/pdf/`
and either run `make ingest` or let the watcher pick them up — every statement
must reconcile to its printed totals to the cent or the import is refused with
the exact difference (after the haiku → haiku+diff → sonnet retry ladder).
`tests/test_real_pdfs.py` stops skipping and asserts reconciliation as soon as
the folder has PDFs.

Requirement on the machine that runs ingestion: Claude Code installed and
logged in (`claude` on PATH). Statement/email content is processed by the
`claude` CLI under your own Claude account.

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
