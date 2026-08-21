"""PDF -> DB ingest pipeline: LLM extraction, dedupe, email-row merge."""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import date as date_type, timedelta
from pathlib import Path

from ingest import llm
from ingest.categorize import categorize, load_rules
from ingest.common import ParsedStatement, ParseError, clean_description, file_sha256
from ingest.transfers import detect_internal_transfers


@dataclass
class IngestResult:
    path: str
    status: str                 # 'imported' | 'duplicate' | 'error'
    bank: str | None = None
    statement_id: int | None = None
    inserted: int = 0
    merged_from_email: int = 0  # email rows upgraded to this statement
    skipped_existing: int = 0   # dedupe_key already present
    error: str | None = None


sha256_file = file_sha256  # canonical implementation lives in ingest.common


def cents_str(amount_cents: int) -> str:
    sign = "-" if amount_cents < 0 else ""
    c = abs(amount_cents)
    return f"{sign}{c // 100}.{c % 100:02d}"


def dedupe_key(bank: str, last4: str, date: str, amount_cents: int, description_clean: str) -> str:
    raw = f"{bank}|{last4}|{date}|{cents_str(amount_cents)}|{description_clean}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def upsert_account(con: sqlite3.Connection, bank: str, kind: str, last4: str) -> int:
    row = con.execute(
        "SELECT id FROM accounts WHERE bank=? AND last4=?", (bank, last4)
    ).fetchone()
    if row:
        return row["id"]
    cur = con.execute(
        "INSERT INTO accounts(bank, kind, last4) VALUES (?,?,?)", (bank, kind, last4)
    )
    return cur.lastrowid


def _find_email_twin(
    con: sqlite3.Connection, account_id: int, date: str, amount_cents: int
) -> sqlite3.Row | None:
    """Email-sourced row for the same account/amount within ±2 days, not yet
    attached to a statement. A PDF row matching one must merge, not duplicate."""
    d = date_type.fromisoformat(date)
    lo = (d - timedelta(days=2)).isoformat()
    hi = (d + timedelta(days=2)).isoformat()
    return con.execute(
        "SELECT * FROM transactions"
        " WHERE account_id=? AND source='email' AND statement_id IS NULL"
        " AND date BETWEEN ? AND ? AND round(amount*100) = ?"
        " ORDER BY date LIMIT 1",
        (account_id, lo, hi, amount_cents),
    ).fetchone()


def insert_transaction(
    con: sqlite3.Connection,
    account_id: int,
    bank: str,
    last4: str,
    *,
    source: str,
    date: str,
    description_raw: str,
    amount_cents: int,
    statement_id: int | None = None,
    category_id: int | None = None,
) -> str:
    """Insert one transaction. Returns 'inserted' | 'merged' | 'skipped'."""
    description_clean = clean_description(description_raw)
    key = dedupe_key(bank, last4, date, amount_cents, description_clean)

    existing = con.execute(
        "SELECT id FROM transactions WHERE dedupe_key=?", (key,)
    ).fetchone()
    if existing:
        return "skipped"

    if source == "email":
        # Reverse guard: the statement already imported this movement — an
        # email arriving late (or a cursor replay) must not double count.
        d = date_type.fromisoformat(date)
        pdf_twin = con.execute(
            "SELECT 1 FROM transactions"
            " WHERE account_id=? AND source='pdf' AND date BETWEEN ? AND ?"
            " AND CAST(round(amount*100) AS INTEGER) = ? LIMIT 1",
            (
                account_id,
                (d - timedelta(days=2)).isoformat(),
                (d + timedelta(days=2)).isoformat(),
                amount_cents,
            ),
        ).fetchone()
        if pdf_twin:
            return "skipped"

    if source == "pdf":
        twin = _find_email_twin(con, account_id, date, amount_cents)
        if twin:
            # PDF confirms the email row: upgrade it in place (PDF is authoritative
            # for date and description) instead of inserting a double-count.
            con.execute(
                "UPDATE transactions SET statement_id=?, source='pdf', date=?,"
                " description_raw=?, description_clean=?, dedupe_key=?"
                " WHERE id=?",
                (statement_id, date, description_raw, description_clean, key, twin["id"]),
            )
            return "merged"

    con.execute(
        "INSERT INTO transactions(account_id, statement_id, source, date,"
        " description_raw, description_clean, amount, currency, category_id, dedupe_key)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            account_id,
            statement_id,
            source,
            date,
            description_raw,
            description_clean,
            amount_cents / 100.0,
            "MXN",
            category_id,
            key,
        ),
    )
    return "inserted"


def import_statement(
    con: sqlite3.Connection,
    statement: ParsedStatement,
    *,
    source_path: str,
    sha256: str,
) -> IngestResult:
    """Insert an already-extracted statement (accounts, statement row, txns,
    categorization, transfer pairing). Shared by LLM ingest and the demo seed."""
    result = IngestResult(path=source_path, status="error", bank=statement.bank)
    dup = con.execute("SELECT id FROM statements WHERE sha256=?", (sha256,)).fetchone()
    if dup:
        result.status = "duplicate"
        result.statement_id = dup["id"]
        return result

    account_id = upsert_account(con, statement.bank, statement.kind, statement.last4)
    cur = con.execute(
        "INSERT INTO statements(account_id, period_start, period_end, source_path, sha256)"
        " VALUES (?,?,?,?,?)",
        (account_id, statement.period_start, statement.period_end, source_path, sha256),
    )
    statement_id = cur.lastrowid
    result.statement_id = statement_id

    rules = load_rules(con)
    for txn in statement.transactions:
        outcome = insert_transaction(
            con,
            account_id,
            statement.bank,
            statement.last4,
            source="pdf",
            date=txn.date,
            description_raw=txn.description,
            amount_cents=txn.amount_cents,
            statement_id=statement_id,
            category_id=categorize(con, rules, clean_description(txn.description)),
        )
        if outcome == "inserted":
            result.inserted += 1
        elif outcome == "merged":
            result.merged_from_email += 1
        else:
            result.skipped_existing += 1

    detect_internal_transfers(con)
    con.commit()
    result.status = "imported"
    return result


def ingest_pdf(con: sqlite3.Connection, path: str | Path) -> IngestResult:
    path = str(path)
    result = IngestResult(path=path, status="error")
    try:
        digest = sha256_file(path)
        dup = con.execute(
            "SELECT id FROM statements WHERE sha256=?", (digest,)
        ).fetchone()
        if dup:
            result.status = "duplicate"
            result.statement_id = dup["id"]
            return result

        # LLM extraction (cache -> haiku -> haiku+diff -> sonnet -> refuse).
        # extract_statement reconciles to the cent or raises.
        statement = llm.extract_statement(con, path, sha256=digest)
        return import_statement(con, statement, source_path=path, sha256=digest)
    except ParseError as exc:
        con.rollback()
        result.error = str(exc)
        return result


def ingest_dir(con: sqlite3.Connection, directory: str | Path) -> list[IngestResult]:
    pdfs = sorted(
        p for p in Path(directory).glob("*") if p.suffix.lower() == ".pdf"
    )
    return [ingest_pdf(con, p) for p in pdfs]
