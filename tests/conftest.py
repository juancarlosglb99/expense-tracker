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
