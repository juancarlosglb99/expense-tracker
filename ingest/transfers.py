"""Internal transfer detection: Santander -> AMEX credit-card payments.

The payment shows up twice — an expense on the Santander side and income
("PAGO RECIBIDO") on the AMEX side. Both legs must carry the category
'Transferencia interna' so spend totals exclude them.

Seed rules usually catch each leg by pattern; this detector additionally pairs
opposite-sign, equal-amount rows in different accounts within ±3 days where at
least one leg already looks like a transfer, and flags BOTH legs — covering
descriptions the patterns miss (e.g. bank app wording changes).
"""
from __future__ import annotations

import re
import sqlite3

TRANSFER_CATEGORY = "Transferencia interna"
TRANSFER_HINT = re.compile(
    r"PAGO (TDC|TARJETA)|PAGO RECIBIDO|SU PAGO|TRASPASO|TRANSFERENCIA A TARJETA"
)


def transfer_category_id(con: sqlite3.Connection) -> int:
    return con.execute(
        "SELECT id FROM categories WHERE name=?", (TRANSFER_CATEGORY,)
    ).fetchone()["id"]


def detect_internal_transfers(con: sqlite3.Connection) -> int:
    """Pair and flag both legs. Returns the number of rows whose category changed."""
    tid = transfer_category_id(con)
    pairs = con.execute(
        """
        SELECT a.id AS neg_id, b.id AS pos_id,
               a.category_id AS neg_cat, b.category_id AS pos_cat,
               a.description_clean AS neg_desc, b.description_clean AS pos_desc,
               abs(julianday(b.date) - julianday(a.date)) AS day_gap
        FROM transactions a
        JOIN transactions b
          ON b.account_id != a.account_id
         AND CAST(round(b.amount * 100) AS INTEGER) = -CAST(round(a.amount * 100) AS INTEGER)
         AND abs(julianday(b.date) - julianday(a.date)) <= 3
        WHERE a.amount < 0 AND b.amount > 0
        ORDER BY day_gap, a.id, b.id
        """
    ).fetchall()

    used: set[int] = set()
    changed = 0
    for p in pairs:
        if p["neg_id"] in used or p["pos_id"] in used:
            continue
        looks_like_transfer = (
            p["neg_cat"] == tid
            or p["pos_cat"] == tid
            or TRANSFER_HINT.search(p["neg_desc"] or "")
            or TRANSFER_HINT.search(p["pos_desc"] or "")
        )
        if not looks_like_transfer:
            continue
        used.add(p["neg_id"])
        used.add(p["pos_id"])
        for row_id, current in ((p["neg_id"], p["neg_cat"]), (p["pos_id"], p["pos_cat"])):
            if current != tid:
                con.execute(
                    "UPDATE transactions SET category_id=? WHERE id=?", (tid, row_id)
                )
                changed += 1
    return changed
