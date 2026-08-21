"""Live reconciliation over the REAL statements in inbox/pdf/.

Skips when inbox/pdf has no PDFs or the claude CLI is unavailable. Each real
statement must import with cent-exact reconciliation (extract_statement refuses
otherwise), and re-ingesting must be a no-op.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from api.config import inbox_path
from ingest.llm import cli_available
from ingest.pipeline import ingest_pdf

INBOX = inbox_path()  # honors GASTOS_INBOX; defaults to ~/Documents/Gastos/inbox
REAL_PDFS = sorted(INBOX.glob("*.pdf"))

pytestmark = [
    pytest.mark.skipif(not REAL_PDFS, reason=f"no real PDFs in {INBOX}"),
    pytest.mark.skipif(not cli_available(), reason="claude CLI not on PATH"),
]


@pytest.mark.parametrize("pdf", REAL_PDFS, ids=lambda p: p.name)
def test_real_statement_reconciles_to_the_cent(
    db: sqlite3.Connection, pdf: Path
) -> None:
    result = ingest_pdf(db, pdf)
    assert result.status == "imported", f"{pdf.name}: {result.error}"
    assert result.inserted + result.merged_from_email > 0

    # extract_statement only returns after cent-exact reconciliation; re-verify
    # the stored rows sum against the cached printed totals anyway.
    import json

    from ingest.common import file_sha256
    from ingest.llm import normalize_statement, statement_discrepancy

    cached = db.execute(
        "SELECT json FROM extractions WHERE sha256=?", (file_sha256(pdf),)
    ).fetchone()
    assert cached is not None
    assert statement_discrepancy(normalize_statement(json.loads(cached["json"]))) is None

    again = ingest_pdf(db, pdf)
    assert again.status == "duplicate"
