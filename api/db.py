"""SQLite access + tiny migration runner (numbered .sql files in migrations/)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from api.config import ROOT, db_path

MIGRATIONS_DIR = ROOT / "migrations"


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """New connection with sane defaults. One connection per thread — never share."""
    target = Path(path) if path is not None else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: a connection is scoped to one request (or one
    # background worker) and never used concurrently, but FastAPI may run an
    # async endpoint on the event loop while its sync dependency ran in the
    # threadpool — same request, different thread.
    con = sqlite3.connect(target, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def migrate(con: sqlite3.Connection) -> list[str]:
    """Apply pending migrations in filename order. Returns the ones applied."""
    con.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations("
        " version TEXT PRIMARY KEY,"
        " applied_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    done = {row[0] for row in con.execute("SELECT version FROM schema_migrations")}
    applied: list[str] = []
    for sql_file in sorted(MIGRATIONS_DIR.glob("[0-9]*.sql")):
        if sql_file.name in done:
            continue
        con.executescript(sql_file.read_text())
        con.execute("INSERT INTO schema_migrations(version) VALUES (?)", (sql_file.name,))
        con.commit()
        applied.append(sql_file.name)
    return applied


def open_db(path: Path | str | None = None) -> sqlite3.Connection:
    """Connect and ensure schema is current. When a migration lands (e.g. new
    seed rules), uncategorized rows are re-matched so existing databases pick
    the new rules up without a manual backfill."""
    con = connect(path)
    if migrate(con):
        from ingest.categorize import apply_rules_to_uncategorized

        apply_rules_to_uncategorized(con)
    return con
