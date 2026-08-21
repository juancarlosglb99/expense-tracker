"""Gastos API."""
from __future__ import annotations

import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field

from api import queries
from api.config import inbox_path
from api.db import open_db
from api.state import STATE
from ingest.categorize import apply_rules_to_uncategorized, sin_categoria_id
from ingest.pipeline import ingest_pdf

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from api import config
    from api.watcher import InboxWatcher

    from api.email_poller import EmailPoller

    con = open_db()
    con.close()
    watcher = None
    poller = None
    if config.watcher_enabled():
        watcher = InboxWatcher(inbox_path(), interval=config.watch_interval())
        watcher.start()
    if config.email_poller_enabled():
        poller = EmailPoller(interval=config.email_poll_interval())
        poller.start()
    yield
    if watcher:
        watcher.stop()
    if poller:
        poller.stop()


app = FastAPI(title="Gastos API", lifespan=lifespan)


def get_db() -> sqlite3.Connection:
    con = open_db()
    try:
        yield con
    finally:
        con.close()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "service": "gastos"}


@app.get("/api/summary")
def summary(month: str | None = None, con: sqlite3.Connection = Depends(get_db)) -> dict:
    if month and not re.fullmatch(r"\d{4}-\d{2}", month):
        raise HTTPException(422, "month must be YYYY-MM")
    return queries.summary(con, month)


@app.get("/api/transactions")
def transactions(
    date_from: str | None = None,
    date_to: str | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    q: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
    con: sqlite3.Connection = Depends(get_db),
) -> dict:
    if source and source not in ("pdf", "email"):
        raise HTTPException(422, "source must be pdf or email")
    return queries.list_transactions(
        con,
        date_from=date_from,
        date_to=date_to,
        account_id=account_id,
        category_id=category_id,
        q=q,
        source=source,
        limit=max(1, min(limit, 500)),
        offset=max(0, offset),
    )


class CategoryPatch(BaseModel):
    category_id: int


@app.patch("/api/transactions/{txn_id}")
def patch_transaction(
    txn_id: int, payload: CategoryPatch, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    txn = con.execute("SELECT id FROM transactions WHERE id=?", (txn_id,)).fetchone()
    if not txn:
        raise HTTPException(404, "transaction not found")
    category = con.execute(
        "SELECT id FROM categories WHERE id=?", (payload.category_id,)
    ).fetchone()
    if not category:
        raise HTTPException(422, "category does not exist")
    con.execute(
        "UPDATE transactions SET category_id=? WHERE id=?", (payload.category_id, txn_id)
    )
    con.commit()
    row = con.execute(queries.TXN_SELECT + " WHERE t.id=?", (txn_id,)).fetchone()
    return queries.txn_dict(row)


@app.get("/api/categories")
def categories(con: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    return queries.categories_list(con)


@app.get("/api/categories/monthly")
def categories_monthly(
    months: int = 12, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    return queries.categories_monthly(con, months=max(1, min(months, 36)))


def rule_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "pattern": row["pattern"],
        "category_id": row["category_id"],
        "category_name": row["category_name"],
        "priority": row["priority"],
        "match_kind": row["match_kind"],
    }


RULES_SELECT = (
    "SELECT r.*, c.name AS category_name FROM category_rules r"
    " JOIN categories c ON c.id = r.category_id"
)


@app.get("/api/rules")
def rules(con: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    return [rule_dict(r) for r in con.execute(RULES_SELECT + " ORDER BY r.priority, r.id")]


class RulePayload(BaseModel):
    pattern: str = Field(min_length=2, max_length=200)
    category_id: int
    priority: int = 70
    match_kind: str = "contains"


def _validate_rule(con: sqlite3.Connection, payload: RulePayload) -> None:
    if payload.match_kind not in ("contains", "regex"):
        raise HTTPException(422, "match_kind must be contains or regex")
    if payload.match_kind == "regex":
        try:
            re.compile(payload.pattern)
        except re.error as exc:
            raise HTTPException(422, f"invalid regex: {exc}")
    if not con.execute(
        "SELECT 1 FROM categories WHERE id=?", (payload.category_id,)
    ).fetchone():
        raise HTTPException(422, "category does not exist")


@app.post("/api/rules", status_code=201)
def create_rule(payload: RulePayload, con: sqlite3.Connection = Depends(get_db)) -> dict:
    _validate_rule(con, payload)
    cur = con.execute(
        "INSERT INTO category_rules(pattern, category_id, priority, match_kind)"
        " VALUES (?,?,?,?)",
        (payload.pattern.strip(), payload.category_id, payload.priority, payload.match_kind),
    )
    applied = apply_rules_to_uncategorized(con)
    row = con.execute(RULES_SELECT + " WHERE r.id=?", (cur.lastrowid,)).fetchone()
    return {**rule_dict(row), "applied_to": applied}


@app.put("/api/rules/{rule_id}")
def update_rule(
    rule_id: int, payload: RulePayload, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    if not con.execute(
        "SELECT 1 FROM category_rules WHERE id=?", (rule_id,)
    ).fetchone():
        raise HTTPException(404, "rule not found")
    _validate_rule(con, payload)
    con.execute(
        "UPDATE category_rules SET pattern=?, category_id=?, priority=?, match_kind=?"
        " WHERE id=?",
        (payload.pattern.strip(), payload.category_id, payload.priority, payload.match_kind, rule_id),
    )
    applied = apply_rules_to_uncategorized(con)
    row = con.execute(RULES_SELECT + " WHERE r.id=?", (rule_id,)).fetchone()
    return {**rule_dict(row), "applied_to": applied}


@app.delete("/api/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, con: sqlite3.Connection = Depends(get_db)) -> None:
    cur = con.execute("DELETE FROM category_rules WHERE id=?", (rule_id,))
    con.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, "rule not found")


class RuleFromTransaction(BaseModel):
    transaction_id: int
    category_id: int
    pattern: str | None = None  # default: the transaction's clean description


@app.post("/api/rules/from-transaction", status_code=201)
def rule_from_transaction(
    payload: RuleFromTransaction, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    txn = con.execute(
        "SELECT * FROM transactions WHERE id=?", (payload.transaction_id,)
    ).fetchone()
    if not txn:
        raise HTTPException(404, "transaction not found")
    rule = RulePayload(
        pattern=(payload.pattern or txn["description_clean"]).strip(),
        category_id=payload.category_id,
        priority=70,
        match_kind="contains",
    )
    _validate_rule(con, rule)
    cur = con.execute(
        "INSERT INTO category_rules(pattern, category_id, priority, match_kind)"
        " VALUES (?,?,?,?)",
        (rule.pattern, rule.category_id, rule.priority, rule.match_kind),
    )
    # Categorize the source row itself, then sweep other uncategorized rows.
    con.execute(
        "UPDATE transactions SET category_id=? WHERE id=?",
        (payload.category_id, payload.transaction_id),
    )
    applied = apply_rules_to_uncategorized(con)
    row = con.execute(RULES_SELECT + " WHERE r.id=?", (cur.lastrowid,)).fetchone()
    return {**rule_dict(row), "applied_to": applied + 1}


@app.get("/api/accounts")
def accounts(con: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    return queries.accounts_list(con)


@app.get("/api/statements")
def statements(con: sqlite3.Connection = Depends(get_db)) -> dict:
    return queries.statements_and_gaps(con)


@app.post("/api/import")
async def import_pdf(
    file: UploadFile, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    name = Path(file.filename or "estado_de_cuenta.pdf").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(422, "solo se aceptan archivos PDF")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "archivo demasiado grande (máx 20 MB)")
    if not content.startswith(b"%PDF"):
        raise HTTPException(422, "el archivo no parece ser un PDF")

    inbox = inbox_path()
    inbox.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    target = inbox / f"upload_{stamp}_{re.sub(r'[^A-Za-z0-9._-]', '_', name)}"
    target.write_bytes(content)

    result = ingest_pdf(con, target)
    if result.status != "imported":
        # Keep the inbox clean: only successfully imported statements stay.
        target.unlink(missing_ok=True)
    return {
        "status": result.status,
        "bank": result.bank,
        "statement_id": result.statement_id,
        "inserted": result.inserted,
        "merged_from_email": result.merged_from_email,
        "error": result.error,
        "saved_as": target.name if result.status == "imported" else None,
    }


@app.get("/api/analytics")
def analytics(
    months: int = 12,
    merchant_months: int = 3,
    con: sqlite3.Connection = Depends(get_db),
) -> dict:
    from api import analytics as analytics_mod

    return analytics_mod.analytics(
        con, months=max(1, min(months, 36)), merchant_months=max(1, min(merchant_months, 12))
    )


@app.get("/api/budgets")
def budgets(con: sqlite3.Connection = Depends(get_db)) -> dict:
    from api import analytics as analytics_mod

    overview = analytics_mod.budgets_overview(con)
    overview.pop("_transfer_category_id", None)
    return overview


class BudgetPayload(BaseModel):
    monthly_cents: int | None = None


@app.put("/api/budgets/{category_id}")
def put_budget(
    category_id: int, payload: BudgetPayload, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    from api import analytics as analytics_mod

    if not con.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone():
        raise HTTPException(404, "category not found")
    if payload.monthly_cents is not None and payload.monthly_cents < 0:
        raise HTTPException(422, "monthly_cents must be >= 0")
    analytics_mod.put_budget(con, category_id, payload.monthly_cents)
    return {"category_id": category_id, "monthly_cents": payload.monthly_cents or None}


class SavingsGoalPayload(BaseModel):
    monthly_cents: int | None = None


@app.put("/api/settings/savings-goal")
def put_savings_goal(
    payload: SavingsGoalPayload, con: sqlite3.Connection = Depends(get_db)
) -> dict:
    from api import analytics as analytics_mod

    if payload.monthly_cents is not None and payload.monthly_cents < 0:
        raise HTTPException(422, "monthly_cents must be >= 0")
    analytics_mod.put_setting(
        con,
        "savings_goal_cents",
        str(payload.monthly_cents) if payload.monthly_cents else None,
    )
    return {"savings_goal_cents": payload.monthly_cents or None}


@app.get("/api/sync/status")
def sync_status(con: sqlite3.Connection = Depends(get_db)) -> dict:
    snapshot = STATE.snapshot()
    cursors = [
        {"account": r["account"], "last_uid": r["last_uid"]}
        for r in con.execute("SELECT * FROM email_cursor ORDER BY account")
    ]
    snapshot["email"]["cursors"] = cursors
    snapshot["uncategorized_count"] = queries.uncategorized_count(con)
    snapshot["data_version"] = queries.data_version(con)
    return snapshot


# --- static dashboard (production: single port 8000) --------------------------
# `make build` writes web/dist; this catch-all serves it — real files (hashed
# assets, favicons) as-is, anything else falls back to index.html so React
# Router owns /transacciones, /cuentas, etc. Registered last: /api/* routes
# above always win, and unknown /api paths still 404 as JSON, never as HTML.

from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

from api.config import ROOT  # noqa: E402

WEB_DIST = ROOT / "web" / "dist"


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "not found")
    if not WEB_DIST.is_dir():
        return JSONResponse(
            status_code=503,
            content={
                "detail": "dashboard bundle not built — run `make build` "
                "(or use the Vite dev server on :5173 via `make dev`)"
            },
        )
    if path:
        candidate = (WEB_DIST / path).resolve()
        # stay inside dist/ — no traversal via encoded segments
        if candidate.is_file() and candidate.is_relative_to(WEB_DIST.resolve()):
            return FileResponse(candidate)
    return FileResponse(WEB_DIST / "index.html")
