"""Bank notification email ingestion (Santander + AMEX, one email per transaction).

MIME decoding and DB semantics live here; the actual field extraction is done by
the local Claude Code CLI in ingest/llm.py (batched up to 20 emails per call,
cached per email sha256). Sender-domain filtering stays as a cheap pre-filter so
unrelated mail is never sent for extraction.
"""
from __future__ import annotations

import email
import email.policy
import sqlite3
from dataclasses import dataclass
from html.parser import HTMLParser

from ingest import llm
from ingest.categorize import categorize, load_rules
from ingest.common import bytes_sha256, clean_description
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


def decode_for_extraction(raw: bytes) -> tuple[str | None, str]:
    """(bank-from-sender or None, 'Subject: ...\\n<body text>') for one raw email."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    bank = bank_from_sender(msg.get("From", ""))
    body = " ".join(message_text(msg).split())
    return bank, f"From: {msg.get('From', '')}\nSubject: {msg.get('Subject', '')}\n{body}"


def extract_email_txns(
    con: sqlite3.Connection, raw_messages: list[bytes]
) -> list[ParsedEmailTxn | None]:
    """Extract transactions from raw emails via the CLI (aligned 1:1 with input).

    Emails whose sender is not a known bank domain are never sent for extraction
    and map to None.
    """
    decoded: list[tuple[str, str] | None] = []
    for raw in raw_messages:
        bank, text = decode_for_extraction(raw)
        decoded.append((bytes_sha256(raw), text) if bank else None)

    to_extract = [item for item in decoded if item is not None]
    results = llm.extract_emails(con, to_extract) if to_extract else {}

    out: list[ParsedEmailTxn | None] = []
    for item in decoded:
        if item is None:
            out.append(None)
            continue
        norm = results.get(item[0])
        out.append(ParsedEmailTxn(**norm) if norm else None)
    return out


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
        messages = sorted(fetch_fn(domains, last_uid), key=lambda pair: pair[0])
        if not messages:
            continue
        max_uid = max(uid for uid, _ in messages)
        txns = extract_email_txns(con, [raw for _, raw in messages])
        for (_uid, _raw), txn in zip(messages, txns):
            stats["fetched"] += 1
            if txn is None or txn.bank != account:
                stats["unparsed"] += 1
                continue
            outcome = ingest_email_txn(con, txn)
            stats["inserted" if outcome == "inserted" else "skipped"] += 1
        if max_uid != last_uid:
            cursor_set(con, account, max_uid)
    con.commit()
    return stats
