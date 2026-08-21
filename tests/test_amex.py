from __future__ import annotations

from pathlib import Path

import pytest

from ingest import amex
from tests.fixtures.statements_data import AMEX_STATEMENTS, full_desc

FIXTURES = Path(__file__).parent / "fixtures"


def doc_order_rows(spec: dict) -> list[dict]:
    return spec["credits"] + spec["charges"]


@pytest.mark.parametrize("spec", AMEX_STATEMENTS, ids=lambda s: s["id"])
def test_parses_and_reconciles_to_the_cent(spec: dict) -> None:
    parsed = amex.parse(str(FIXTURES / spec["filename"]))

    assert parsed.bank == "amex"
    assert parsed.kind == "credit"
    assert parsed.last4 == spec["last4"]
    assert (parsed.period_start, parsed.period_end) == spec["period"]

    assert parsed.printed_charges_cents == -sum(
        r["amount_cents"] for r in spec["charges"]
    )
    assert parsed.printed_credits_cents == sum(
        r["amount_cents"] for r in spec["credits"]
    )
    assert parsed.sum_negative_cents() == parsed.printed_charges_cents
    assert parsed.sum_positive_cents() == parsed.printed_credits_cents

    rows = doc_order_rows(spec)
    assert len(parsed.transactions) == len(rows)
    year = int(spec["period"][0][:4])
    for txn, row in zip(parsed.transactions, rows):
        assert txn.date == f"{year:04d}-{row['mon']:02d}-{row['day']:02d}"
        assert txn.amount_cents == row["amount_cents"]
        assert txn.description == full_desc(row)


def test_hardcoded_totals_pin_ground_truth() -> None:
    june, july = AMEX_STATEMENTS
    assert june["expected_cargos_cents"] == 2739895
    assert june["expected_pagos_cents"] == 815000
    parsed = amex.parse(str(FIXTURES / june["filename"]))
    assert parsed.printed_charges_cents == 2739895
    assert parsed.printed_credits_cents == 815000
    parsed7 = amex.parse(str(FIXTURES / july["filename"]))
    assert parsed7.printed_charges_cents == 775932
    assert parsed7.printed_credits_cents == 950000


def test_truncation_trap_rows_after_pagebreak_survive() -> None:
    """The June fixture page-breaks mid-charges with no repeated banner/header.

    If the parser reset section state per page, rows 17..28 of the charges
    section would vanish and reconciliation would be off by exactly their sum.
    """
    june = AMEX_STATEMENTS[0]
    assert june["charges_page_break_after"] == 16
    parsed = amex.parse(str(FIXTURES / june["filename"]))
    tail = june["charges"][16:]
    parsed_amounts = [t.amount_cents for t in parsed.transactions]
    for row in tail:
        assert row["amount_cents"] in parsed_amounts
    assert len(parsed.transactions) == len(june["credits"]) + len(june["charges"])


def test_sign_convention_charges_negative_payments_positive() -> None:
    june = AMEX_STATEMENTS[0]
    parsed = amex.parse(str(FIXTURES / june["filename"]))
    by_desc = {t.description: t for t in parsed.transactions}
    assert by_desc["PAGO RECIBIDO GRACIAS"].amount_cents == 800000  # positive
    assert by_desc["NETFLIX COM"].amount_cents == -21900            # negative
