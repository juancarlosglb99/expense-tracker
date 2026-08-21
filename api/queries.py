"""Canonical aggregation queries. Spend NEVER counts internal transfers."""
from __future__ import annotations

import sqlite3

from ingest.transfers import transfer_category_id


def month_spend_cents(con: sqlite3.Connection, month: str) -> int:
    """Total spent in YYYY-MM as positive cents: negative amounts only,
    'Transferencia interna' excluded (a card payment is not spend)."""
    tid = transfer_category_id(con)
    row = con.execute(
        "SELECT COALESCE(sum(CAST(round(-amount * 100) AS INTEGER)), 0) AS c"
        " FROM transactions"
        " WHERE substr(date, 1, 7) = ? AND amount < 0"
        " AND (category_id IS NULL OR category_id != ?)",
        (month, tid),
    ).fetchone()
    return row["c"]


def month_income_cents(con: sqlite3.Connection, month: str) -> int:
    """Income received in YYYY-MM as positive cents, transfers excluded."""
    tid = transfer_category_id(con)
    row = con.execute(
        "SELECT COALESCE(sum(CAST(round(amount * 100) AS INTEGER)), 0) AS c"
        " FROM transactions"
        " WHERE substr(date, 1, 7) = ? AND amount > 0"
        " AND (category_id IS NULL OR category_id != ?)",
        (month, tid),
    ).fetchone()
    return row["c"]
