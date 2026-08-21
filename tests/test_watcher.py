from __future__ import annotations

import shutil
import time
from pathlib import Path

from api.db import open_db
from api.state import STATE
from api.watcher import InboxWatcher

FIXTURES = Path(__file__).parent / "fixtures"


def wait_until(predicate, timeout: float = 10.0, step: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def txn_count(db_path: Path) -> int:
    con = open_db(db_path)
    try:
        return con.execute("SELECT count(*) c FROM transactions").fetchone()["c"]
    finally:
        con.close()


def statement_count(db_path: Path) -> int:
    con = open_db(db_path)
    try:
        return con.execute("SELECT count(*) c FROM statements").fetchone()["c"]
    finally:
        con.close()


def test_watcher_auto_ingests_dropped_pdf(tmp_path: Path, fake_claude) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    db_path = tmp_path / "w.db"
    open_db(db_path).close()  # migrate up front

    watcher = InboxWatcher(inbox, db_path=db_path, interval=0.1)
    watcher.start()
    try:
        shutil.copy(FIXTURES / "santander_2026_06.pdf", inbox / "dropped.pdf")
        assert wait_until(lambda: txn_count(db_path) == 24), "watcher never ingested"

        # Same content, different name: sha256 dedupe -> zero new rows.
        shutil.copy(FIXTURES / "santander_2026_06.pdf", inbox / "dropped_copy.pdf")
        assert wait_until(
            lambda: any(
                e["file"] == "dropped_copy.pdf" and e["status"] == "duplicate"
                for e in STATE.snapshot()["watcher"]["recent"]
            )
        ), "duplicate drop never processed"
        assert txn_count(db_path) == 24
        assert statement_count(db_path) == 1

        # A second, different statement is picked up too.
        shutil.copy(FIXTURES / "amex_2026_06.pdf", inbox / "amex.pdf")
        assert wait_until(lambda: statement_count(db_path) == 2)
        assert txn_count(db_path) == 24 + 30
    finally:
        watcher.stop()
    assert not watcher.is_alive()
