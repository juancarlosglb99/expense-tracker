from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from api.main import app

EXPECTED_TABLES = {
    "accounts",
    "statements",
    "transactions",
    "categories",
    "category_rules",
    "email_cursor",
    "extractions",
    "budgets",
    "settings",
    "schema_migrations",
}


def test_migration_creates_full_schema(db: sqlite3.Connection) -> None:
    tables = {
        row["name"]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert EXPECTED_TABLES <= tables


def test_migration_is_idempotent(db: sqlite3.Connection) -> None:
    from api.db import migrate

    assert migrate(db) == []  # second run applies nothing


def test_sign_check_constraints(db: sqlite3.Connection) -> None:
    import pytest

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO accounts(bank, kind, last4) VALUES ('bbva','debit','1234')"
        )


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True
