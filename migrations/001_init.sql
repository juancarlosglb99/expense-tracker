-- Gastos schema v1. Dates are ISO-8601 TEXT (YYYY-MM-DD). Amounts: MXN, expenses
-- negative, income/payments positive.

CREATE TABLE accounts (
  id         INTEGER PRIMARY KEY,
  bank       TEXT NOT NULL CHECK (bank IN ('santander','amex')),
  kind       TEXT NOT NULL CHECK (kind IN ('debit','credit')),
  last4      TEXT NOT NULL,
  UNIQUE (bank, last4)
);

CREATE TABLE statements (
  id           INTEGER PRIMARY KEY,
  account_id   INTEGER NOT NULL REFERENCES accounts(id),
  period_start TEXT NOT NULL,
  period_end   TEXT NOT NULL,
  source_path  TEXT,
  sha256       TEXT NOT NULL UNIQUE,
  imported_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE categories (
  id        INTEGER PRIMARY KEY,
  name      TEXT NOT NULL UNIQUE,
  parent_id INTEGER REFERENCES categories(id),
  icon      TEXT,
  color     TEXT
);

CREATE TABLE transactions (
  id                INTEGER PRIMARY KEY,
  account_id        INTEGER NOT NULL REFERENCES accounts(id),
  statement_id      INTEGER REFERENCES statements(id),
  source            TEXT NOT NULL CHECK (source IN ('pdf','email')),
  date              TEXT NOT NULL,
  description_raw   TEXT NOT NULL,
  description_clean TEXT NOT NULL,
  amount            REAL NOT NULL,
  currency          TEXT NOT NULL DEFAULT 'MXN',
  category_id       INTEGER REFERENCES categories(id),
  dedupe_key        TEXT NOT NULL UNIQUE,
  created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE category_rules (
  id          INTEGER PRIMARY KEY,
  pattern     TEXT NOT NULL,
  category_id INTEGER NOT NULL REFERENCES categories(id),
  priority    INTEGER NOT NULL DEFAULT 100,
  match_kind  TEXT NOT NULL CHECK (match_kind IN ('contains','regex'))
);

CREATE TABLE email_cursor (
  account  TEXT PRIMARY KEY,
  last_uid INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX idx_txn_date     ON transactions(date);
CREATE INDEX idx_txn_account  ON transactions(account_id);
CREATE INDEX idx_txn_category ON transactions(category_id);
CREATE INDEX idx_txn_source   ON transactions(source);
CREATE INDEX idx_rules_priority ON category_rules(priority);
