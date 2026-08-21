from __future__ import annotations

import sqlite3
from pathlib import Path

from api.queries import month_income_cents, month_spend_cents
from ingest.pipeline import ingest_pdf, insert_transaction, upsert_account
from ingest.transfers import detect_internal_transfers, transfer_category_id
from tests.fixtures.statements_data import AMEX_STATEMENTS, SANTANDER_STATEMENTS

FIXTURES = Path(__file__).parent / "fixtures"


def ingest_june(db: sqlite3.Connection) -> None:
    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")


def test_both_payment_legs_are_flagged(db: sqlite3.Connection, fake_claude) -> None:
    ingest_june(db)
    tid = transfer_category_id(db)
    santander_leg = db.execute(
        "SELECT * FROM transactions WHERE round(amount*100) = -800000"
    ).fetchone()
    amex_leg = db.execute(
        "SELECT * FROM transactions WHERE round(amount*100) = 800000"
    ).fetchone()
    assert santander_leg["category_id"] == tid
    assert amex_leg["category_id"] == tid


def test_pairing_flags_legs_rules_missed(db: sqlite3.Connection, fake_claude) -> None:
    """A payment whose wording matches no seed rule still gets flagged when its
    opposite leg pairs with it."""
    ingest_june(db)
    santander = db.execute(
        "SELECT id FROM accounts WHERE bank='santander'"
    ).fetchone()["id"]
    amex = db.execute("SELECT id FROM accounts WHERE bank='amex'").fetchone()["id"]

    # Wording no rule knows; the AMEX side says PAGO RECIBIDO (the hint).
    insert_transaction(
        db, santander, "santander", "4567", source="pdf", date="2026-06-25",
        description_raw="ENVIO BANCA MOVIL REF 771122", amount_cents=-999999,
    )
    insert_transaction(
        db, amex, "amex", "0005", source="pdf", date="2026-06-26",
        description_raw="PAGO RECIBIDO GRACIAS", amount_cents=999999,
    )
    changed = detect_internal_transfers(db)
    tid = transfer_category_id(db)
    rows = db.execute(
        "SELECT category_id FROM transactions WHERE abs(round(amount*100)) = 999999"
    ).fetchall()
    assert changed >= 1
    assert all(r["category_id"] == tid for r in rows)


def test_unrelated_equal_amounts_are_not_flagged(db: sqlite3.Connection, fake_claude) -> None:
    """Equal amounts across accounts with no transfer hint stay untouched."""
    ingest_june(db)
    santander = db.execute(
        "SELECT id FROM accounts WHERE bank='santander'"
    ).fetchone()["id"]
    amex = db.execute("SELECT id FROM accounts WHERE bank='amex'").fetchone()["id"]
    insert_transaction(
        db, santander, "santander", "4567", source="pdf", date="2026-06-27",
        description_raw="OXXO SUC ROMA", amount_cents=-77700,
    )
    insert_transaction(
        db, amex, "amex", "0005", source="pdf", date="2026-06-27",
        description_raw="BONIFICACION CASHBACK EXTRA", amount_cents=77700,
    )
    detect_internal_transfers(db)
    tid = transfer_category_id(db)
    oxxo = db.execute(
        "SELECT category_id FROM transactions WHERE description_raw='OXXO SUC ROMA'"
    ).fetchone()
    assert oxxo["category_id"] != tid


def june_expected_spend_cents() -> int:
    """Ground truth from fixture data: June-dated negatives across both June
    statements, minus the -8,000.00 card payment (internal transfer)."""
    santander_june = SANTANDER_STATEMENTS[0]
    amex_june = AMEX_STATEMENTS[0]
    santander_neg = -sum(
        r["amount_cents"] for r in santander_june["rows"] if r["amount_cents"] < 0
    )
    amex_june_charges = -sum(
        r["amount_cents"]
        for r in amex_june["charges"]
        if r["mon"] == 6 and r["amount_cents"] < 0
    )
    return santander_neg - 800000 + amex_june_charges


def test_spend_totals_exclude_internal_transfers(db: sqlite3.Connection, fake_claude) -> None:
    ingest_june(db)
    expected = june_expected_spend_cents()
    assert expected == 2753205  # $27,532.05, hand-pinned
    assert month_spend_cents(db, "2026-06") == expected


def test_income_totals_exclude_the_amex_leg(db: sqlite3.Connection, fake_claude) -> None:
    ingest_june(db)
    # June income: Santander NOMINA 18,500.00 + SPEI RECIBIDO 2,350.00.
    # The +8,000.00 PAGO RECIBIDO leg must NOT count as income.
    assert month_income_cents(db, "2026-06") == 1850000 + 235000
