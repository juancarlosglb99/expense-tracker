"""Bank notification email parsing (Santander + AMEX, one email per transaction).

Each bank has a small list of PATTERNS (regex + sign + description template)
matched against the accent-stripped, whitespace-collapsed body text. When a real
template drifts from these fixtures, the fix is one regex here — run
tests/test_emails.py to confirm.
"""
from __future__ import annotations

import email
import email.policy
import re
import sqlite3
from dataclasses import dataclass
from html.parser import HTMLParser

from ingest.categorize import categorize, load_rules
from ingest.common import cents, clean_description, strip_accents
from ingest.pipeline import insert_transaction, upsert_account
from ingest.transfers import detect_internal_transfers

BANK_KIND = {"santander": "debit", "amex": "credit"}

SENDER_DOMAINS = {
    "santander": ("santander.com.mx",),
    "amex": ("americanexpress.com.mx", "aexp.com"),
}


@dataclass
class ParsedEmailTxn:
    bank: str
    last4: str
    date: str          # ISO
    description: str
    amount_cents: int  # signed


@dataclass
class EmailPattern:
    regex: re.Pattern
    sign: int
    describe: str  # format template using regex group names


def _p(pattern: str, sign: int, describe: str) -> EmailPattern:
    return EmailPattern(re.compile(pattern, re.IGNORECASE), sign, describe)

AMOUNT = r"\$\s*(?P<amount>[\d,]+\.\d{2})"
LAST4 = r"terminacion\s*(?P<last4>\d{4})"
DATE = r"(?P<date>\d{2}/\d{2}/\d{4})"

PATTERNS: dict[str, list[EmailPattern]] = {
    "santander": [
        _p(
            rf"Compra realizada por {AMOUNT} en (?P<merchant>.+?) con su tarjeta(?: de debito)? {LAST4} el {DATE}",
            -1,
            "{merchant}",
        ),
        _p(
            rf"Cargo por {AMOUNT} por (?P<merchant>.+?) en su cuenta {LAST4} el {DATE}",
            -1,
            "{merchant}",
        ),
        _p(
            rf"transferencia SPEI por {AMOUNT} de (?P<merchant>.+?) en su cuenta {LAST4} el {DATE}",
            +1,
            "SPEI RECIBIDO {merchant}",
        ),
        _p(
            rf"Retiro en cajero por {AMOUNT} con su tarjeta {LAST4} el {DATE}",
            -1,
            "RETIRO CAJERO",
        ),
    ],
    "amex": [
        _p(
            rf"cargo por {AMOUNT} en (?P<merchant>.+?) con su Tarjeta American Express {LAST4} el {DATE}",
            -1,
            "{merchant}",
        ),
        _p(
            rf"Compra realizada: (?P<merchant>.+?) por {AMOUNT}\. Tarjeta {LAST4}\. Fecha:? {DATE}",
            -1,
            "{merchant}",
        ),
        _p(
            rf"Hemos recibido su pago por {AMOUNT}\. Tarjeta {LAST4}\. Fecha:? {DATE}",
            +1,
            "PAGO RECIBIDO GRACIAS",
        ),
    ],
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[str] = []

    def handle_data(self, data: str) -> None:
        self.chunks.append(data)

    def text(self) -> str:
        return " ".join(self.chunks)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return parser.text()


def bank_from_sender(sender: str) -> str | None:
    lower = sender.lower()
    for bank, domains in SENDER_DOMAINS.items():
        if any(d in lower for d in domains):
            return bank
    return None


def message_text(msg: email.message.Message) -> str:
    parts: list[str] = []
    for part in msg.walk():
        content_type = part.get_content_type()
        if content_type == "text/plain":
            parts.append(part.get_content())
        elif content_type == "text/html":
            parts.append(html_to_text(part.get_content()))
    return " ".join(parts)


def _iso_from_dmy(dmy: str) -> str:
    day, mon, year = dmy.split("/")
    return f"{year}-{mon}-{day}"


def parse_email_bytes(raw: bytes) -> ParsedEmailTxn | None:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    bank = bank_from_sender(msg.get("From", ""))
    if bank is None:
        return None
    text = strip_accents(" ".join(message_text(msg).split()))
    for pattern in PATTERNS[bank]:
        match = pattern.regex.search(text)
        if not match:
            continue
        groups = match.groupdict()
        description = pattern.describe.format(**groups).strip()
        return ParsedEmailTxn(
            bank=bank,
            last4=groups["last4"],
            date=_iso_from_dmy(groups["date"]),
            description=description,
            amount_cents=pattern.sign * cents(groups["amount"]),
        )
    return None


def ingest_email_txn(con: sqlite3.Connection, txn: ParsedEmailTxn) -> str:
    """Insert one email transaction. Returns insert_transaction's outcome."""
    account_id = upsert_account(con, txn.bank, BANK_KIND[txn.bank], txn.last4)
    rules = load_rules(con)
    outcome = insert_transaction(
        con,
        account_id,
        txn.bank,
        txn.last4,
        source="email",
        date=txn.date,
        description_raw=txn.description,
        amount_cents=txn.amount_cents,
        category_id=categorize(con, rules, clean_description(txn.description)),
    )
    if outcome == "inserted":
        detect_internal_transfers(con)
    con.commit()
    return outcome


# --- IMAP cursor -------------------------------------------------------------

def cursor_get(con: sqlite3.Connection, account: str) -> int:
    row = con.execute(
        "SELECT last_uid FROM email_cursor WHERE account=?", (account,)
    ).fetchone()
    return row["last_uid"] if row else 0


def cursor_set(con: sqlite3.Connection, account: str, uid: int) -> None:
    con.execute(
        "INSERT INTO email_cursor(account, last_uid) VALUES (?,?)"
        " ON CONFLICT(account) DO UPDATE SET last_uid=excluded.last_uid",
        (account, uid),
    )


def sync_cycle(con: sqlite3.Connection, fetch_fn) -> dict:
    """One poll pass. fetch_fn(domains, last_uid) -> list[(uid, raw_bytes)].
    Never re-scans below the stored UID cursor."""
    stats = {"fetched": 0, "inserted": 0, "skipped": 0, "unparsed": 0}
    for account, domains in SENDER_DOMAINS.items():
        last_uid = cursor_get(con, account)
        messages = fetch_fn(domains, last_uid)
        max_uid = last_uid
        for uid, raw in sorted(messages, key=lambda pair: pair[0]):
            stats["fetched"] += 1
            max_uid = max(max_uid, uid)
            txn = parse_email_bytes(raw)
            if txn is None or txn.bank != account:
                stats["unparsed"] += 1
                continue
            outcome = ingest_email_txn(con, txn)
            stats["inserted" if outcome == "inserted" else "skipped"] += 1
        if max_uid != last_uid:
            cursor_set(con, account, max_uid)
    con.commit()
    return stats
