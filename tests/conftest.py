from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from api.db import open_db

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def db(tmp_path: Path) -> sqlite3.Connection:
    con = open_db(tmp_path / "test.db")
    yield con
    con.close()


@pytest.fixture()
def fake_claude(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Replace ingest.llm.run_claude with a perfect extractor for the sample
    statement PDFs (keyed by content sha256, so renamed/re-saved copies still
    resolve). Returns the list of calls made, for assertions."""
    import ingest.llm as llm

    from ingest.common import file_sha256
    from tests.fixtures.statements_data import (
        AMEX_STATEMENTS,
        SANTANDER_STATEMENTS,
        to_extraction_json,
    )

    by_sha = {
        file_sha256(FIXTURES / spec["filename"]): to_extraction_json(spec)
        for spec in SANTANDER_STATEMENTS + AMEX_STATEMENTS
    }
    calls: list[dict] = []

    def fake_run(prompt: str, model: str, max_turns: int, timeout: int) -> str:
        calls.append({"prompt": prompt, "model": model, "max_turns": max_turns})
        match = re.search(r"Read the PDF at (\S+?\.pdf)", prompt)
        if match:
            data = by_sha.get(file_sha256(match.group(1)))
            if data is None:
                raise AssertionError(f"fake_claude: unknown PDF {match.group(1)}")
            return json.dumps(data)
        raise AssertionError("fake_claude: unrecognized prompt shape")

    monkeypatch.setattr(llm, "run_claude", fake_run)
    monkeypatch.setattr(llm, "cli_available", lambda: True)
    return calls


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_claude: list[dict]):
    """TestClient wired to a fresh migrated DB via GASTOS_DB. LLM extraction is
    mocked (fake_claude) so API tests never invoke the real CLI."""
    from fastapi.testclient import TestClient

    from api.main import app

    monkeypatch.setenv("GASTOS_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("GASTOS_INBOX", str(tmp_path / "inbox"))
    monkeypatch.setenv("GASTOS_WATCHER", "0")  # watcher has its own tests
    monkeypatch.setenv("GASTOS_EMAIL", "0")    # poller has its own tests
    with TestClient(app) as test_client:
        yield test_client
