from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from api.db import open_db


@pytest.fixture()
def db(tmp_path: Path) -> sqlite3.Connection:
    con = open_db(tmp_path / "test.db")
    yield con
    con.close()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """TestClient wired to a fresh migrated DB via GASTOS_DB."""
    from fastapi.testclient import TestClient

    from api.main import app

    monkeypatch.setenv("GASTOS_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("GASTOS_INBOX", str(tmp_path / "inbox"))
    monkeypatch.setenv("GASTOS_WATCHER", "0")  # watcher has its own tests
    monkeypatch.setenv("GASTOS_EMAIL", "0")    # poller has its own tests
    with TestClient(app) as test_client:
        yield test_client
