from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from ingest.detect import detect_bank
from ingest.pipeline import ingest_dir, ingest_pdf
from tests.fixtures.statements_data import AMEX_STATEMENTS, SANTANDER_STATEMENTS

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("filename", "expected"),
    [(s["filename"], "santander") for s in SANTANDER_STATEMENTS]
    + [(s["filename"], "amex") for s in AMEX_STATEMENTS],
)
def test_detects_bank_from_content(filename: str, expected: str) -> None:
    assert detect_bank(str(FIXTURES / filename)) == expected


def test_santander_mentioning_amex_is_not_misidentified() -> None:
    """Regression (hilo): June Santander contains 'PAGO TDC AMERICAN EXPRESS'
    movement text; a contains-anywhere detector would say amex."""
    from ingest import santander

    june = FIXTURES / "santander_2026_06.pdf"
    parsed = santander.parse(str(june))
    assert any("AMERICAN EXPRESS" in t.description for t in parsed.transactions)
    assert detect_bank(str(june)) == "santander"


def test_detection_ignores_filename(tmp_path: Path) -> None:
    disguised = tmp_path / "amex_estado_de_cuenta.pdf"
    shutil.copy(FIXTURES / "santander_2026_06.pdf", disguised)
    assert detect_bank(str(disguised)) == "santander"


def test_ingest_pdf_imports_all_rows(db: sqlite3.Connection) -> None:
    result = ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    assert result.status == "imported"
    assert result.bank == "santander"
    assert result.inserted == 24

    account = db.execute("SELECT * FROM accounts").fetchone()
    assert (account["bank"], account["kind"], account["last4"]) == ("santander", "debit", "4567")
    statement = db.execute("SELECT * FROM statements").fetchone()
    assert statement["period_start"] == "2026-06-01"

    oxxo = db.execute(
        "SELECT * FROM transactions WHERE description_raw='OXXO SUC CONDESA CDMX'"
    ).fetchone()
    assert oxxo["amount"] == -185.50
    assert oxxo["source"] == "pdf"
    assert oxxo["description_clean"] == "OXXO SUC CONDESA CDMX"


def test_ingest_same_pdf_twice_is_noop(db: sqlite3.Connection) -> None:
    first = ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")
    assert first.status == "imported"
    count = db.execute("SELECT count(*) c FROM transactions").fetchone()["c"]

    second = ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")
    assert second.status == "duplicate"
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == count
    assert db.execute("SELECT count(*) c FROM statements").fetchone()["c"] == 1


def test_ingest_same_content_different_name_is_noop(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")
    renamed = tmp_path / "renombrado_cualquier_cosa.pdf"
    shutil.copy(FIXTURES / "amex_2026_06.pdf", renamed)
    result = ingest_pdf(db, renamed)
    assert result.status == "duplicate"


def test_ingest_dir_imports_everything(db: sqlite3.Connection, tmp_path: Path) -> None:
    for spec in SANTANDER_STATEMENTS + AMEX_STATEMENTS:
        shutil.copy(FIXTURES / spec["filename"], tmp_path / spec["filename"])
    results = ingest_dir(db, tmp_path)
    assert [r.status for r in results] == ["imported"] * 4
    total_rows = sum(len(s["rows"]) for s in SANTANDER_STATEMENTS) + sum(
        len(s["credits"]) + len(s["charges"]) for s in AMEX_STATEMENTS
    )
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == total_rows
    assert db.execute("SELECT count(*) c FROM accounts").fetchone()["c"] == 2


def test_ingest_non_statement_pdf_reports_error(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    from fpdf import FPDF

    junk = tmp_path / "junk.pdf"
    doc = FPDF(unit="pt", format="letter")
    doc.add_page()
    doc.set_font("helvetica", size=10)
    doc.text(40, 50, "RECETA DE COCINA - TACOS AL PASTOR")
    doc.output(str(junk))

    result = ingest_pdf(db, junk)
    assert result.status == "error"
    assert result.error
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 0
