from __future__ import annotations

from pathlib import Path

import pytest

from ingest import santander
from tests.fixtures.statements_data import (
    SANTANDER_STATEMENTS,
    full_desc,
    sum_negative,
    sum_positive,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("spec", SANTANDER_STATEMENTS, ids=lambda s: s["id"])
def test_parses_and_reconciles_to_the_cent(spec: dict) -> None:
    parsed = santander.parse(str(FIXTURES / spec["filename"]))

    assert parsed.bank == "santander"
    assert parsed.kind == "debit"
    assert parsed.last4 == spec["last4"]
    assert (parsed.period_start, parsed.period_end) == spec["period"]

    # Printed control totals match ground truth, and parsed rows sum to them
    # exactly (parse() already calls reconcile(), asserted explicitly anyway).
    assert parsed.printed_charges_cents == sum_negative(spec["rows"])
    assert parsed.printed_credits_cents == sum_positive(spec["rows"])
    assert parsed.sum_negative_cents() == parsed.printed_charges_cents
    assert parsed.sum_positive_cents() == parsed.printed_credits_cents

    # Row-by-row equality: date, signed amount, full (wrap-joined) description.
    assert len(parsed.transactions) == len(spec["rows"])
    year_month = spec["period"][0][:7]
    for txn, row in zip(parsed.transactions, spec["rows"]):
        assert txn.date == f"{year_month}-{row['day']:02d}"
        assert txn.amount_cents == row["amount_cents"]
        assert txn.description == full_desc(row)


def test_hardcoded_totals_pin_ground_truth() -> None:
    """Literals hand-computed once — guards against generator+parser sharing a bug."""
    june, july = SANTANDER_STATEMENTS
    assert sum_negative(june["rows"]) == june["expected_retiros_cents"] == 2512323
    assert sum_positive(june["rows"]) == june["expected_depositos_cents"] == 2085000
    assert sum_negative(july["rows"]) == july["expected_retiros_cents"] == 1870183
    assert sum_positive(july["rows"]) == july["expected_depositos_cents"] == 1970000

    parsed = santander.parse(str(FIXTURES / june["filename"]))
    assert parsed.printed_charges_cents == 2512323
    assert parsed.printed_credits_cents == 2085000


def test_multipage_statement_keeps_all_rows() -> None:
    june = SANTANDER_STATEMENTS[0]
    assert june["page_break_after"] is not None  # fixture really is multi-page
    parsed = santander.parse(str(FIXTURES / june["filename"]))
    assert len(parsed.transactions) == 24


def test_wrapped_descriptions_are_joined() -> None:
    june = SANTANDER_STATEMENTS[0]
    parsed = santander.parse(str(FIXTURES / june["filename"]))
    by_amount = {t.amount_cents: t for t in parsed.transactions}
    assert (
        by_amount[-750000].description
        == "SPEI ENVIADO BANORTE JUAN PEREZ REF 0012345 CONCEPTO RENTA DEPTO"
    )
    assert (
        by_amount[-800000].description
        == "PAGO TDC AMERICAN EXPRESS SPEI TARJETA TERMINACION 0005"
    )
