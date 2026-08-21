"""American Express México credit statement parser.

Layout: RESUMEN with printed totals, then movement sections
"PAGOS Y CREDITOS" and "CARGOS, COMPRAS Y OTROS CARGOS", each with rows
FECHA | DESCRIPCION | IMPORTE (single amount column, unsigned).
The section a row lives in decides the sign: charges -> negative,
payments/credits ("PAGO RECIBIDO") -> positive.

Known trap (inherited from hilo): long statements page-break MID-SECTION and
continuation pages repeat no banner and no column header. Section state must
persist across pages or the tail of the statement is silently dropped — that is
exactly the truncation bug reconciliation catches.
"""
from __future__ import annotations

import re

from ingest.common import (
    AMOUNT_TOKEN_RE,
    MONTHS_ES,
    ParsedStatement,
    ParsedTransaction,
    ParseError,
    cents,
    date_from_daymon,
    strip_accents,
)
from ingest.pdftext import extract_lines, full_text

PERIOD_RE = re.compile(
    r"PERIODO:?\s+DEL\s+(\d{1,2})/([A-Z]{3})/(\d{4})\s+AL\s+(\d{1,2})/([A-Z]{3})/(\d{4})"
)
CARD_RE = re.compile(r"(?:NO\.?\s*DE\s*TARJETA|NUMERO\s+DE\s+TARJETA)[:\s]+([X\d\- ]{8,})")
DATE_TOKEN_RE = re.compile(r"^(\d{2})-([A-Z]{3})$")
TOTAL_CARGOS_RE = re.compile(r"TOTAL\s+DE\s+CARGOS\s+\$?([\d,]+\.\d{2})")
TOTAL_PAGOS_RE = re.compile(r"TOTAL\s+DE\s+PAGOS\s+Y\s+CREDITOS\s+\$?([\d,]+\.\d{2})")

CREDITS_BANNER = re.compile(r"^PAGOS\s+Y\s+CREDITOS\b")
CHARGES_BANNER = re.compile(r"^CARGOS[\s,]")


def _iso(day: str, mon: str, year: str) -> str:
    return f"{int(year):04d}-{MONTHS_ES[mon]:02d}-{int(day):02d}"


def parse(path: str) -> ParsedStatement:
    lines = extract_lines(path)
    text = strip_accents(full_text(lines).upper())

    period = PERIOD_RE.search(text)
    if not period:
        raise ParseError(f"amex: period line not found in {path}")
    d1, m1, y1, d2, m2, y2 = period.groups()
    period_start, period_end = _iso(d1, m1, y1), _iso(d2, m2, y2)

    card = CARD_RE.search(text)
    if not card:
        raise ParseError(f"amex: card number not found in {path}")
    digits = re.sub(r"\D", "", card.group(1))
    if len(digits) < 4:
        raise ParseError(f"amex: card number too masked to get last4 in {path}")
    last4 = digits[-4:]

    total_cargos = TOTAL_CARGOS_RE.search(text)
    total_pagos = TOTAL_PAGOS_RE.search(text)
    if not total_cargos or not total_pagos:
        raise ParseError(f"amex: printed totals not found in {path}")

    txns: list[ParsedTransaction] = []
    section: str | None = None  # 'credits' | 'charges' — persists across pages
    desc_left: float | None = None
    last_txn_line_index: int | None = None

    for index, line in enumerate(lines):
        upper = strip_accents(line.text.upper())
        has_amount = any(AMOUNT_TOKEN_RE.match(w.text) for w in line.words)

        # Section banners never carry amounts ("TOTAL DE CARGOS ..." does).
        if not has_amount:
            if CREDITS_BANNER.match(upper):
                section = "credits"
                continue
            if CHARGES_BANNER.match(upper):
                section = "charges"
                continue
            for w in line.words:
                if strip_accents(w.text.upper()) == "DESCRIPCION":
                    desc_left = w.x0

        first = line.words[0]
        date_match = DATE_TOKEN_RE.match(first.text.upper())
        if date_match and date_match.group(2) in MONTHS_ES and section is not None:
            amount_words = [w for w in line.words if AMOUNT_TOKEN_RE.match(w.text)]
            if not amount_words:
                continue
            day, mon = int(date_match.group(1)), MONTHS_ES[date_match.group(2)]
            date = date_from_daymon(day, mon, period_start, period_end)
            amount_cents = cents(amount_words[-1].text)
            description = " ".join(
                w.text for w in line.words[1:] if w is not amount_words[-1]
            ).strip()
            signed = amount_cents if section == "credits" else -amount_cents
            txns.append(
                ParsedTransaction(date=date, description=description, amount_cents=signed)
            )
            last_txn_line_index = index
            continue

        # Wrapped description continuation (no date, no amount, description x).
        if (
            last_txn_line_index is not None
            and index == last_txn_line_index + 1
            and not has_amount
            and desc_left is not None
            and abs(first.x0 - desc_left) < 30
        ):
            txns[-1].description += " " + line.text
            last_txn_line_index = index

    if not txns:
        raise ParseError(f"amex: no movements parsed in {path}")

    statement = ParsedStatement(
        bank="amex",
        kind="credit",
        last4=last4,
        period_start=period_start,
        period_end=period_end,
        transactions=txns,
        printed_charges_cents=cents(total_cargos.group(1)),
        printed_credits_cents=cents(total_pagos.group(1)),
    )
    statement.reconcile()
    return statement
