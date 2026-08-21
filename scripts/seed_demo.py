"""Seed the DB with the sample statements' ground-truth data — deterministic,
zero LLM calls. Used by `make verify` so the gate never depends on live
extraction. Statement sha256 is the REAL sha of the matching sample PDF in
tests/fixtures/, so re-uploading that PDF through the UI is a pure duplicate
no-op (short-circuits before any extraction).

Run: .venv/bin/python scripts/seed_demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.db import open_db                      # noqa: E402
from ingest.common import file_sha256           # noqa: E402
from ingest.pipeline import import_statement    # noqa: E402
from tests.fixtures.statements_data import (    # noqa: E402
    AMEX_STATEMENTS,
    SANTANDER_STATEMENTS,
    to_parsed_statement,
)


def main() -> int:
    con = open_db()
    imported = duplicates = 0
    try:
        for spec in SANTANDER_STATEMENTS + AMEX_STATEMENTS:
            pdf = ROOT / "tests" / "fixtures" / spec["filename"]
            result = import_statement(
                con,
                to_parsed_statement(spec),
                source_path=str(pdf),
                sha256=file_sha256(pdf),
            )
            if result.status == "imported":
                imported += 1
            else:
                duplicates += 1
        total = con.execute("SELECT count(*) c FROM transactions").fetchone()["c"]
        print(f"seeded {imported} statements ({duplicates} already present); transactions: {total}")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
