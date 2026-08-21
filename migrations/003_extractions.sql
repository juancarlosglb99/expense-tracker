-- LLM extraction cache: one row per unique input (statement PDF or alert email,
-- keyed by content sha256). Consulted before any CLI call so no input is ever
-- processed twice within a database.

CREATE TABLE extractions (
  sha256     TEXT PRIMARY KEY,
  model      TEXT NOT NULL,
  json       TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
