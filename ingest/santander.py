"""Santander México debit statement parser.

Layout: DETALLE DE MOVIMIENTOS table with columns
FECHA | FOLIO | DESCRIPCION | DEPOSITOS | RETIROS | SALDO.
Dates print as DD-MMM (Spanish, no year); the year comes from the period line.
Amount columns are classified positionally against the header centers — the same
number string can be either a deposit or a withdrawal, only x-position tells.

Sign convention: RETIROS -> negative, DEPOSITOS -> positive.

Known trap (inherited from hilo): SPEI descriptions name other banks and even
AMERICAN EXPRESS — bank detection must never look at movement text, only at the
issuer header. See ingest/detect.py.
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
from ingest.pdftext import Line, Word, extract_lines, full_text, nearest_column

PERIOD_RE = re.compile(
    r"PERIODO\s+DEL\s+(\d{1,2})/([A-Z]{3})/(\d{4})\s+AL\s+(\d{1,2})/([A-Z]{3})/(\d{4})"
)
ACCOUNT_RE = re.compile(r"NO\.?\s*DE\s*CUENTA[:\s]+([\d\- ]{6,})")
DATE_TOKEN_RE = re.compile(r"^(\d{2})-([A-Z]{3})$")
FOLIO_RE = re.compile(r"^\d{4,10}$")
TOTAL_RETIROS_RE = re.compile(r"TOTAL\s+DE\s+RETIROS\s+\$?([\d,]+\.\d{2})")
TOTAL_DEPOSITOS_RE = re.compile(r"TOTAL\s+DE\s+DEPOSITOS\s+\$?([\d,]+\.\d{2})")

COLUMN_NAMES = ("DEPOSITOS", "RETIROS", "SALDO")


def _iso(day: str, mon: str, year: str) -> str:
    return f"{int(year):04d}-{MONTHS_ES[mon]:02d}-{int(day):02d}"


def _header_columns(line: Line) -> dict[str, float] | None:
    """If this line is the movements table header, return column name -> x center."""
    texts = [strip_accents(w.text.upper()) for w in line.words]
    if "FECHA" not in texts or "DESCRIPCION" not in texts:
        return None
    columns: dict[str, float] = {}
    for w, t in zip(line.words, texts):
        if t in COLUMN_NAMES:
            columns[t] = w.center
    return columns if len(columns) == len(COLUMN_NAMES) else None


def parse(path: str) -> ParsedStatement:
    lines = extract_lines(path)
    text = strip_accents(full_text(lines).upper())

    period = PERIOD_RE.search(text)
    if not period:
        raise ParseError(f"santander: period line not found in {path}")
    d1, m1, y1, d2, m2, y2 = period.groups()
    period_start, period_end = _iso(d1, m1, y1), _iso(d2, m2, y2)

    account = ACCOUNT_RE.search(text)
    if not account:
        raise ParseError(f"santander: account number not found in {path}")
    digits = re.sub(r"\D", "", account.group(1))
    last4 = digits[-4:]

    total_retiros = TOTAL_RETIROS_RE.search(text)
    total_depositos = TOTAL_DEPOSITOS_RE.search(text)
    if not total_retiros or not total_depositos:
        raise ParseError(f"santander: printed period totals not found in {path}")

    txns: list[ParsedTransaction] = []
    columns: dict[str, float] | None = None
    desc_left: float | None = None    # left edge of DESCRIPCION column
    folio_center: float | None = None  # digits under this header are folios, not text
    last_txn_line_index: int | None = None

    for index, line in enumerate(lines):
        header = _header_columns(line)
        if header is not None:
            columns = header
            for w in line.words:
                t = strip_accents(w.text.upper())
                if t == "DESCRIPCION":
                    desc_left = w.x0
                elif t == "FOLIO":
                    folio_center = w.center
            continue
        if columns is None:
            continue

        first = line.words[0]
        date_match = DATE_TOKEN_RE.match(first.text.upper())
        amount_words = [w for w in line.words if AMOUNT_TOKEN_RE.match(w.text)]

        if date_match and date_match.group(2) in MONTHS_ES:
            day, mon = int(date_match.group(1)), MONTHS_ES[date_match.group(2)]
            date = date_from_daymon(day, mon, period_start, period_end)

            deposit_cents: int | None = None
            withdrawal_cents: int | None = None
            for w in amount_words:
                column = nearest_column(w.center, columns)
                if column == "DEPOSITOS":
                    deposit_cents = cents(w.text)
                elif column == "RETIROS":
                    withdrawal_cents = cents(w.text)
                # SALDO ignored on purpose
            if deposit_cents is None and withdrawal_cents is None:
                raise ParseError(
                    f"santander: movement line without deposit/withdrawal: {line.text!r}"
                )

            # Description = everything after the date except amount-column numbers
            # and the folio (identified by column position — descriptions legally
            # contain digit runs like "ATM 4402", so pattern alone is not enough).
            desc_words = []
            for w in line.words[1:]:
                if w in amount_words:
                    continue
                if (
                    folio_center is not None
                    and FOLIO_RE.match(w.text)
                    and abs(w.center - folio_center) < 20
                ):
                    continue
                desc_words.append(w)
            description = " ".join(w.text for w in desc_words).strip()
            amount_cents = (
                deposit_cents if deposit_cents is not None else -(withdrawal_cents or 0)
            )
            txns.append(
                ParsedTransaction(date=date, description=description, amount_cents=amount_cents)
            )
            last_txn_line_index = index
            continue

        # Wrapped description continuation: immediately follows a movement line,
        # starts inside the description column, and carries no amounts.
        if (
            last_txn_line_index is not None
            and index == last_txn_line_index + 1
            and not amount_words
            and desc_left is not None
            and abs(first.x0 - desc_left) < 30
        ):
            txns[-1].description += " " + line.text
            last_txn_line_index = index

    if not txns:
        raise ParseError(f"santander: no movements parsed in {path}")

    statement = ParsedStatement(
        bank="santander",
        kind="debit",
        last4=last4,
        period_start=period_start,
        period_end=period_end,
        transactions=txns,
        printed_charges_cents=cents(total_retiros.group(1)),
        printed_credits_cents=cents(total_depositos.group(1)),
    )
    statement.reconcile()
    return statement
