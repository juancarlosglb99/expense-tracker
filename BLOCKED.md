# Blocked — human action needed

## Gmail IMAP credentials (email sync inactive)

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

Nothing else in the project is blocked on this.
