"""Shared parsing primitives: money-in-cents, Spanish months, statement dataclasses."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

MONTHS_ES = {
    "ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12,
}
MONTHS_ES_INV = {v: k for k, v in MONTHS_ES.items()}

AMOUNT_TOKEN_RE = re.compile(r"^\$?-?[\d,]{1,15}\.\d{2}$")


def strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    )


def cents(s: str | float) -> int:
    """'$12,345.67' -> 1234567. Exact — never float math on money strings."""
    if isinstance(s, float):
        return int(round(s * 100))
    clean = s.replace("$", "").replace(",", "").strip()
    negative = clean.startswith("-")
    clean = clean.lstrip("-")
    whole, _, frac = clean.partition(".")
    frac = (frac + "00")[:2]
    value = int(whole or "0") * 100 + int(frac)
    return -value if negative else value


def cents_to_amount(c: int) -> float:
    return c / 100.0


def clean_description(raw: str) -> str:
    """Normalized merchant text used for dedupe keys and rule matching."""
    s = strip_accents(raw.upper())
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


@dataclass
class ParsedTransaction:
    date: str            # ISO YYYY-MM-DD
    description: str     # raw text as printed
    amount_cents: int    # signed: expenses negative, income/payments positive

    @property
    def amount(self) -> float:
        return cents_to_amount(self.amount_cents)


@dataclass
class ParsedStatement:
    bank: str            # 'santander' | 'amex'
    kind: str            # 'debit' | 'credit'
    last4: str
    period_start: str    # ISO
    period_end: str      # ISO
    transactions: list[ParsedTransaction] = field(default_factory=list)
    # Printed control totals (positive cents) used for reconciliation.
    printed_charges_cents: int = 0   # Santander "TOTAL DE RETIROS" / AMEX "TOTAL DE CARGOS"
    printed_credits_cents: int = 0   # Santander "TOTAL DE DEPOSITOS" / AMEX "TOTAL DE PAGOS Y CREDITOS"

    def sum_negative_cents(self) -> int:
        return -sum(t.amount_cents for t in self.transactions if t.amount_cents < 0)

    def sum_positive_cents(self) -> int:
        return sum(t.amount_cents for t in self.transactions if t.amount_cents > 0)

    def reconcile(self) -> None:
        """Raise if parsed transactions do not match printed totals to the cent."""
        errors = []
        if self.sum_negative_cents() != self.printed_charges_cents:
            errors.append(
                f"charges: parsed {self.sum_negative_cents()} != printed {self.printed_charges_cents}"
            )
        if self.sum_positive_cents() != self.printed_credits_cents:
            errors.append(
                f"credits: parsed {self.sum_positive_cents()} != printed {self.printed_credits_cents}"
            )
        if errors:
            raise ReconciliationError(
                f"{self.bank} {self.period_start}..{self.period_end}: " + "; ".join(errors)
            )


class ParseError(Exception):
    pass


class ReconciliationError(ParseError):
    """Extraction did not sum to the printed totals — the import is refused."""


def date_from_daymon(day: int, mon: int, period_start: str, period_end: str) -> str:
    """Resolve DD-MMM (no year) against the statement period, handling Dec->Jan wrap."""
    start_year = int(period_start[:4])
    end_year = int(period_end[:4])
    year = start_year
    if end_year != start_year and mon < int(period_start[5:7]):
        year = end_year
    return f"{year:04d}-{mon:02d}-{day:02d}"
