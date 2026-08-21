"""Canonical aggregation queries. Spend NEVER counts internal transfers."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, datetime
from zoneinfo import ZoneInfo

from ingest.categorize import sin_categoria_id
from ingest.common import clean_description
from ingest.transfers import transfer_category_id

TZ = ZoneInfo("America/Mexico_City")

MONTH_NAMES_ES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def today_cdmx() -> date:
    return datetime.now(TZ).date()


def month_label_es(month: str) -> str:
    """'2026-03' -> 'marzo 2026'."""
    year, mon = month.split("-")
    return f"{MONTH_NAMES_ES[int(mon) - 1]} {year}"


def prev_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    if mon == 1:
        return f"{year - 1}-12"
    return f"{year}-{mon - 1:02d}"


def next_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    if mon == 12:
        return f"{year + 1}-01"
    return f"{year}-{mon + 1:02d}"


def latest_data_month(con: sqlite3.Connection) -> str | None:
    row = con.execute("SELECT max(substr(date,1,7)) m FROM transactions").fetchone()
    return row["m"]


def resolve_month(con: sqlite3.Connection, month: str | None) -> str:
    """Explicit month wins. Otherwise the current CDMX month — unless it has no
    transactions yet (monthly PDFs lag), in which case the latest month with data."""
    if month:
        return month
    current = today_cdmx().strftime("%Y-%m")
    has_current = con.execute(
        "SELECT 1 FROM transactions WHERE substr(date,1,7)=? LIMIT 1", (current,)
    ).fetchone()
    if has_current:
        return current
    return latest_data_month(con) or current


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


TXN_SELECT = """
SELECT t.id, t.date, t.description_raw, t.description_clean, t.amount, t.source,
       t.statement_id, t.created_at,
       a.id AS account_id, a.bank, a.kind, a.last4,
       c.id AS category_id, c.name AS category_name, c.icon AS category_icon,
       c.color AS category_color
FROM transactions t
JOIN accounts a ON a.id = t.account_id
LEFT JOIN categories c ON c.id = t.category_id
"""


def txn_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "date": row["date"],
        "description": row["description_raw"],
        "description_clean": row["description_clean"],
        "amount_cents": int(round(row["amount"] * 100)),
        "source": row["source"],
        "statement_id": row["statement_id"],
        "account": {
            "id": row["account_id"],
            "bank": row["bank"],
            "kind": row["kind"],
            "last4": row["last4"],
        },
        "category": (
            {
                "id": row["category_id"],
                "name": row["category_name"],
                "icon": row["category_icon"],
                "color": row["category_color"],
            }
            if row["category_id"] is not None
            else None
        ),
    }


def uncategorized_count(con: sqlite3.Connection) -> int:
    sid = sin_categoria_id(con)
    return con.execute(
        "SELECT count(*) c FROM transactions WHERE category_id IS NULL OR category_id=?",
        (sid,),
    ).fetchone()["c"]


def summary(con: sqlite3.Connection, month: str | None) -> dict:
    resolved = resolve_month(con, month)
    previous = prev_month(resolved)
    tid = transfer_category_id(con)

    year, mon = int(resolved[:4]), int(resolved[5:7])
    days_in_month = calendar.monthrange(year, mon)[1]
    daily = {f"{resolved}-{d:02d}": 0 for d in range(1, days_in_month + 1)}
    for row in con.execute(
        "SELECT date, COALESCE(sum(CAST(round(-amount*100) AS INTEGER)),0) c"
        " FROM transactions"
        " WHERE substr(date,1,7)=? AND amount < 0"
        " AND (category_id IS NULL OR category_id != ?)"
        " GROUP BY date",
        (resolved, tid),
    ):
        if row["date"] in daily:
            daily[row["date"]] = row["c"]

    top = [
        {
            "id": r["id"],
            "name": r["name"],
            "icon": r["icon"],
            "color": r["color"],
            "spend_cents": r["c"],
        }
        for r in con.execute(
            "SELECT c.id, c.name, c.icon, c.color,"
            " sum(CAST(round(-t.amount*100) AS INTEGER)) c"
            " FROM transactions t JOIN categories c ON c.id = t.category_id"
            " WHERE substr(t.date,1,7)=? AND t.amount < 0"
            " AND c.name NOT IN ('Transferencia interna','Ingresos')"
            " GROUP BY c.id ORDER BY c DESC LIMIT 5",
            (resolved,),
        )
    ]

    recent = [
        txn_dict(r)
        for r in con.execute(TXN_SELECT + " ORDER BY t.date DESC, t.id DESC LIMIT 20")
    ]

    return {
        "month": resolved,
        "month_label": month_label_es(resolved),
        "previous_month": previous,
        "previous_month_label": month_label_es(previous),
        "is_current_month": resolved == today_cdmx().strftime("%Y-%m"),
        "total_spend_cents": month_spend_cents(con, resolved),
        "previous_spend_cents": month_spend_cents(con, previous),
        "total_income_cents": month_income_cents(con, resolved),
        "daily_spend": [
            {"date": d, "spend_cents": c} for d, c in sorted(daily.items())
        ],
        "top_categories": top,
        "recent": recent,
        "uncategorized_count": uncategorized_count(con),
    }


def list_transactions(
    con: sqlite3.Connection,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    q: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    where, params = [], []
    if date_from:
        where.append("t.date >= ?")
        params.append(date_from)
    if date_to:
        where.append("t.date <= ?")
        params.append(date_to)
    if account_id is not None:
        where.append("t.account_id = ?")
        params.append(account_id)
    if category_id is not None:
        where.append("t.category_id = ?")
        params.append(category_id)
    if source:
        where.append("t.source = ?")
        params.append(source)
    if q:
        where.append("t.description_clean LIKE ?")
        params.append(f"%{clean_description(q)}%")
    clause = (" WHERE " + " AND ".join(where)) if where else ""

    total = con.execute(
        "SELECT count(*) c FROM transactions t" + clause, params
    ).fetchone()["c"]
    rows = con.execute(
        TXN_SELECT + clause + " ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return {
        "items": [txn_dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def categories_list(con: sqlite3.Connection) -> list[dict]:
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "parent_id": r["parent_id"],
            "icon": r["icon"],
            "color": r["color"],
            "txn_count": r["txn_count"],
        }
        for r in con.execute(
            "SELECT c.*, (SELECT count(*) FROM transactions t WHERE t.category_id=c.id)"
            " AS txn_count FROM categories c ORDER BY c.name"
        )
    ]


def categories_monthly(con: sqlite3.Connection, months: int = 12) -> dict:
    """Spend by category per month for the trailing window (stacked bar data)."""
    end = latest_data_month(con) or today_cdmx().strftime("%Y-%m")
    month_list: list[str] = []
    cursor = end
    for _ in range(months):
        month_list.append(cursor)
        cursor = prev_month(cursor)
    month_list.reverse()

    rows = con.execute(
        "SELECT substr(t.date,1,7) AS month, c.id, c.name, c.icon, c.color,"
        " sum(CAST(round(-t.amount*100) AS INTEGER)) AS spend"
        " FROM transactions t JOIN categories c ON c.id = t.category_id"
        " WHERE t.amount < 0 AND substr(t.date,1,7) >= ?"
        " AND c.name NOT IN ('Transferencia interna','Ingresos')"
        " GROUP BY month, c.id",
        (month_list[0],),
    ).fetchall()

    by_category: dict[int, dict] = {}
    for r in rows:
        entry = by_category.setdefault(
            r["id"],
            {
                "id": r["id"],
                "name": r["name"],
                "icon": r["icon"],
                "color": r["color"],
                "values": {m: 0 for m in month_list},
            },
        )
        if r["month"] in entry["values"]:
            entry["values"][r["month"]] = r["spend"]

    series = [
        {**e, "values": [e["values"][m] for m in month_list]}
        for e in sorted(
            by_category.values(), key=lambda e: -sum(e["values"].values())
        )
    ]
    return {"months": month_list, "series": series}


def accounts_list(con: sqlite3.Connection) -> list[dict]:
    return [
        {
            "id": r["id"],
            "bank": r["bank"],
            "kind": r["kind"],
            "last4": r["last4"],
            "txn_count": r["txn_count"],
            "first_date": r["first_date"],
            "last_date": r["last_date"],
            "net_flow_cents": int(round((r["net_flow"] or 0) * 100)),
        }
        for r in con.execute(
            "SELECT a.*,"
            " (SELECT count(*) FROM transactions t WHERE t.account_id=a.id) txn_count,"
            " (SELECT min(date) FROM transactions t WHERE t.account_id=a.id) first_date,"
            " (SELECT max(date) FROM transactions t WHERE t.account_id=a.id) last_date,"
            " (SELECT sum(amount) FROM transactions t WHERE t.account_id=a.id) net_flow"
            " FROM accounts a ORDER BY a.bank"
        )
    ]


def _months_covered(period_start: str, period_end: str) -> set[str]:
    result = set()
    cursor = period_start[:7]
    end = period_end[:7]
    while cursor <= end:
        result.add(cursor)
        cursor = next_month(cursor)
    return result


def statements_and_gaps(con: sqlite3.Connection) -> dict:
    statements = [
        {
            "id": r["id"],
            "account": {"id": r["account_id"], "bank": r["bank"], "last4": r["last4"]},
            "period_start": r["period_start"],
            "period_end": r["period_end"],
            "source_path": r["source_path"],
            "imported_at": r["imported_at"],
            "txn_count": r["txn_count"],
        }
        for r in con.execute(
            "SELECT s.*, a.bank, a.last4,"
            " (SELECT count(*) FROM transactions t WHERE t.statement_id=s.id) txn_count"
            " FROM statements s JOIN accounts a ON a.id=s.account_id"
            " ORDER BY a.bank, s.period_start"
        )
    ]

    gaps: list[dict] = []
    by_account: dict[int, list[dict]] = {}
    for s in statements:
        by_account.setdefault(s["account"]["id"], []).append(s)
    for account_id, stmts in by_account.items():
        covered: set[str] = set()
        for s in stmts:
            covered |= _months_covered(s["period_start"], s["period_end"])
        if not covered:
            continue
        cursor, end = min(covered), max(covered)
        while cursor <= end:
            if cursor not in covered:
                gaps.append(
                    {
                        "account": {
                            "id": account_id,
                            "bank": stmts[0]["account"]["bank"],
                            "last4": stmts[0]["account"]["last4"],
                        },
                        "month": cursor,
                        "label": f"falta {month_label_es(cursor)}",
                    }
                )
            cursor = next_month(cursor)
    return {"statements": statements, "gaps": gaps}


def data_version(con: sqlite3.Connection) -> str:
    r = con.execute(
        "SELECT (SELECT count(*) FROM transactions) t,"
        " (SELECT COALESCE(max(id),0) FROM transactions) mt,"
        " (SELECT COALESCE(total(category_id),0) FROM transactions) ct,"
        " (SELECT count(*) FROM statements) s,"
        " (SELECT count(*) FROM category_rules) r,"
        " (SELECT COALESCE(max(id),0) FROM category_rules) mr"
    ).fetchone()
    return f"{r['t']}:{r['mt']}:{int(r['ct'])}:{r['s']}:{r['r']}:{r['mr']}"
