"""Analytics + budget queries. All money is integer cents; spend and income
always exclude 'Transferencia interna' (a card payment is neither)."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta

from api.queries import (
    TXN_SELECT,
    month_income_cents,
    month_label_es,
    month_spend_cents,
    prev_month,
    resolve_month,
    today_cdmx,
    txn_dict,
)
from ingest.transfers import transfer_category_id

WEEKDAY_LABELS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]  # Monday-first

NON_BUDGET_CATEGORIES = ("Transferencia interna", "Ingresos")


def _month_seq_back(end_month: str, count: int) -> list[str]:
    months: list[str] = []
    cursor = end_month
    for _ in range(count):
        months.append(cursor)
        cursor = prev_month(cursor)
    months.reverse()
    return months


def _short_label(month: str) -> str:
    names = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return f"{names[int(month[5:7]) - 1]} {month[2:4]}"


def analytics(con: sqlite3.Connection, months: int = 12, merchant_months: int = 3) -> dict:
    resolved = resolve_month(con, None)
    tid = transfer_category_id(con)
    today = today_cdmx()
    is_current = resolved == today.strftime("%Y-%m")

    month_list = _month_seq_back(resolved, months)
    series = [
        {
            "month": m,
            "label": _short_label(m),
            "spend_cents": month_spend_cents(con, m),
            "income_cents": month_income_cents(con, m),
        }
        for m in month_list
    ]
    for entry in series:
        entry["net_cents"] = entry["income_cents"] - entry["spend_cents"]

    # Averages/rates over complete months that actually have data.
    complete = [
        e for e in series
        if (e["spend_cents"] or e["income_cents"]) and not (is_current and e["month"] == resolved)
    ]
    spend_months = [e for e in complete if e["spend_cents"]]
    avg_monthly_spend = (
        round(sum(e["spend_cents"] for e in spend_months) / len(spend_months))
        if spend_months
        else 0
    )
    income_total = sum(e["income_cents"] for e in complete)
    net_total = sum(e["net_cents"] for e in complete)
    savings_rate = round(net_total / income_total * 100, 1) if income_total else None

    # Current-month projection by run rate.
    projected = None
    if is_current and today.day > 0:
        current_spend = month_spend_cents(con, resolved)
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        projected = round(current_spend / today.day * days_in_month)

    # Daily cumulative pace: resolved vs previous month.
    previous = prev_month(resolved)

    def cumulative(month: str) -> list[int]:
        year, mon = int(month[:4]), int(month[5:7])
        days = calendar.monthrange(year, mon)[1]
        per_day = {d: 0 for d in range(1, days + 1)}
        for row in con.execute(
            "SELECT CAST(substr(date,9,2) AS INT) d,"
            " sum(CAST(round(-amount*100) AS INT)) c"
            " FROM transactions WHERE substr(date,1,7)=? AND amount<0"
            " AND (category_id IS NULL OR category_id != ?) GROUP BY d",
            (month, tid),
        ):
            if row["d"] in per_day:
                per_day[row["d"]] = row["c"]
        out, running = [], 0
        for d in range(1, days + 1):
            running += per_day[d]
            out.append(running)
        return out

    pace = {
        "current": cumulative(resolved),
        "previous": cumulative(previous),
        "current_label": month_label_es(resolved),
        "previous_label": month_label_es(previous),
        "today_day": today.day if is_current else None,
    }

    # Range for merchants / largest / weekday: trailing merchant_months months.
    range_months = _month_seq_back(resolved, max(1, merchant_months))
    range_start = f"{range_months[0]}-01"
    year, mon = int(resolved[:4]), int(resolved[5:7])
    range_end = f"{resolved}-{calendar.monthrange(year, mon)[1]:02d}"

    top_merchants = [
        {"merchant": r["d"], "count": r["n"], "total_cents": r["tot"]}
        for r in con.execute(
            "SELECT description_clean d, count(*) n,"
            " sum(CAST(round(-amount*100) AS INT)) tot"
            " FROM transactions WHERE amount<0 AND date BETWEEN ? AND ?"
            " AND (category_id IS NULL OR category_id != ?)"
            " GROUP BY d ORDER BY tot DESC LIMIT 12",
            (range_start, range_end, tid),
        )
    ]

    largest = [
        txn_dict(r)
        for r in con.execute(
            TXN_SELECT
            + " WHERE t.amount < 0 AND t.date BETWEEN ? AND ?"
            " AND (t.category_id IS NULL OR t.category_id != ?)"
            " ORDER BY t.amount ASC LIMIT 10",
            (range_start, range_end, tid),
        )
    ]

    # Average spend per weekday over the covered data window (calendar-day
    # denominator, so quiet days count as zero instead of vanishing).
    bounds = con.execute(
        "SELECT min(date) lo, max(date) hi FROM transactions WHERE amount < 0"
    ).fetchone()
    weekday_avg = []
    if bounds["lo"]:
        lo, hi = date.fromisoformat(bounds["lo"]), date.fromisoformat(bounds["hi"])
        day_counts = [0] * 7
        cursor = lo
        while cursor <= hi:
            day_counts[cursor.weekday()] += 1
            cursor += timedelta(days=1)
        totals = [0] * 7
        for row in con.execute(
            # SQLite %w: 0=Sunday..6=Saturday -> convert to Monday-first index.
            "SELECT CAST(strftime('%w', date) AS INT) w,"
            " sum(CAST(round(-amount*100) AS INT)) c"
            " FROM transactions WHERE amount<0"
            " AND (category_id IS NULL OR category_id != ?) GROUP BY w",
            (tid,),
        ):
            totals[(row["w"] + 6) % 7] = row["c"]
        weekday_avg = [
            {
                "label": WEEKDAY_LABELS[i],
                "avg_spend_cents": round(totals[i] / day_counts[i]) if day_counts[i] else 0,
            }
            for i in range(7)
        ]

    return {
        "month": resolved,
        "month_label": month_label_es(resolved),
        "is_current_month": is_current,
        "months": series,
        "avg_monthly_spend_cents": avg_monthly_spend,
        "savings_rate_pct": savings_rate,
        "projected_month_spend_cents": projected,
        "pace": pace,
        "top_merchants": top_merchants,
        "largest": largest,
        "weekday_avg": weekday_avg,
        "merchant_months": max(1, merchant_months),
    }


# --- budgets ------------------------------------------------------------------

def get_setting(con: sqlite3.Connection, key: str) -> str | None:
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def put_setting(con: sqlite3.Connection, key: str, value: str | None) -> None:
    if value is None:
        con.execute("DELETE FROM settings WHERE key=?", (key,))
    else:
        con.execute(
            "INSERT INTO settings(key, value) VALUES (?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
    con.commit()


def savings_goal_cents(con: sqlite3.Connection) -> int | None:
    raw = get_setting(con, "savings_goal_cents")
    try:
        return int(raw) if raw is not None else None
    except ValueError:
        return None


def budgets_overview(con: sqlite3.Connection) -> dict:
    resolved = resolve_month(con, None)
    tid = transfer_category_id(con)
    today = today_cdmx()
    is_current = resolved == today.strftime("%Y-%m")
    year, mon = int(resolved[:4]), int(resolved[5:7])
    days_in_month = calendar.monthrange(year, mon)[1]
    days_elapsed = today.day if is_current else days_in_month

    prev3 = [prev_month(resolved)]
    for _ in range(2):
        prev3.append(prev_month(prev3[-1]))

    spent_by_cat = {
        r["category_id"]: r["c"]
        for r in con.execute(
            "SELECT category_id, sum(CAST(round(-amount*100) AS INT)) c"
            " FROM transactions WHERE substr(date,1,7)=? AND amount<0 GROUP BY category_id",
            (resolved,),
        )
    }
    avg3_by_cat: dict[int, list[int]] = {}
    for m in prev3:
        for r in con.execute(
            "SELECT category_id, sum(CAST(round(-amount*100) AS INT)) c"
            " FROM transactions WHERE substr(date,1,7)=? AND amount<0 GROUP BY category_id",
            (m,),
        ):
            avg3_by_cat.setdefault(r["category_id"], []).append(r["c"])

    budgets = {
        r["category_id"]: r["monthly_cents"]
        for r in con.execute("SELECT category_id, monthly_cents FROM budgets")
    }

    items = []
    for cat in con.execute(
        "SELECT * FROM categories WHERE name NOT IN (?,?) ORDER BY name",
        NON_BUDGET_CATEGORIES,
    ):
        months_with = avg3_by_cat.get(cat["id"], [])
        items.append(
            {
                "category": {
                    "id": cat["id"],
                    "name": cat["name"],
                    "icon": cat["icon"],
                    "color": cat["color"],
                },
                "monthly_cents": budgets.get(cat["id"]),
                "spent_cents": spent_by_cat.get(cat["id"], 0),
                "avg3m_cents": round(sum(months_with) / 3) if months_with else 0,
            }
        )
    items.sort(key=lambda i: (-(i["monthly_cents"] or 0), -i["spent_cents"]))

    budget_total = sum(i["monthly_cents"] or 0 for i in items)
    spent_budgeted = sum(i["spent_cents"] for i in items if i["monthly_cents"])
    return {
        "month": resolved,
        "month_label": month_label_es(resolved),
        "is_current_month": is_current,
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
        "savings_goal_cents": savings_goal_cents(con),
        "month_income_cents": month_income_cents(con, resolved),
        "month_spend_cents": month_spend_cents(con, resolved),
        "items": items,
        "totals": {"budget_cents": budget_total, "spent_budgeted_cents": spent_budgeted},
        "_transfer_category_id": tid,  # internal; stripped by the route
    }


def put_budget(con: sqlite3.Connection, category_id: int, monthly_cents: int | None) -> None:
    if monthly_cents is None or monthly_cents <= 0:
        con.execute("DELETE FROM budgets WHERE category_id=?", (category_id,))
    else:
        con.execute(
            "INSERT INTO budgets(category_id, monthly_cents) VALUES (?,?)"
            " ON CONFLICT(category_id) DO UPDATE SET monthly_cents=excluded.monthly_cents",
            (category_id, monthly_cents),
        )
    con.commit()
