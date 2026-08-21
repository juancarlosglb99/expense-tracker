from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from ingest.emails import (
    cursor_get,
    ingest_email_txn,
    parse_email_bytes,
    sync_cycle,
)
from ingest.pipeline import ingest_pdf

EMAILS = Path(__file__).parent / "fixtures" / "emails"
FIXTURES = Path(__file__).parent / "fixtures"

EXPECTED = {
    "santander_compra_oxxo.eml": ("santander", "4567", "2026-08-15", "OXXO CONDESA CDMX", -43250),
    "santander_compra_uber.eml": ("santander", "4567", "2026-08-16", "UBER TRIP CDMX", -18790),
    "santander_cargo_telmex.eml": ("santander", "4567", "2026-08-17", "TELMEX DOMICILIACION", -59900),
    "santander_spei_recibido.eml": ("santander", "4567", "2026-08-18", "SPEI RECIBIDO MARIA LOPEZ HERNANDEZ", 250000),
    "amex_alerta_uber_eats.eml": ("amex", "0005", "2026-08-15", "UBER EATS CDMX", -84520),
    "amex_alerta_amazon.eml": ("amex", "0005", "2026-08-16", "AMAZON MX MARKETPLACE", -129900),
    "amex_compra_starbucks.eml": ("amex", "0005", "2026-08-17", "STARBUCKS REFORMA 222", -14200),
    "amex_pago_recibido.eml": ("amex", "0005", "2026-08-19", "PAGO RECIBIDO GRACIAS", 450000),
}


@pytest.mark.parametrize("name", sorted(EXPECTED), ids=lambda n: n.removesuffix(".eml"))
def test_parses_every_fixture(name: str) -> None:
    txn = parse_email_bytes((EMAILS / name).read_bytes())
    assert txn is not None, f"{name} did not parse"
    bank, last4, date, description, amount = EXPECTED[name]
    assert txn.bank == bank
    assert txn.last4 == last4
    assert txn.date == date
    assert txn.description == description
    assert txn.amount_cents == amount


def test_unknown_sender_is_ignored() -> None:
    raw = b"From: spam@banco-falso.mx\nSubject: x\n\nCargo por $9,999.99 ..."
    assert parse_email_bytes(raw) is None


def test_ingest_email_creates_categorized_row(db: sqlite3.Connection) -> None:
    txn = parse_email_bytes((EMAILS / "santander_compra_oxxo.eml").read_bytes())
    assert ingest_email_txn(db, txn) == "inserted"
    row = db.execute(
        "SELECT t.*, c.name cat FROM transactions t JOIN categories c ON c.id=t.category_id"
    ).fetchone()
    assert row["source"] == "email"
    assert row["statement_id"] is None
    assert row["amount"] == -432.50
    assert row["cat"] == "Alimentos y súper"


def test_same_email_twice_is_noop(db: sqlite3.Connection) -> None:
    txn = parse_email_bytes((EMAILS / "amex_alerta_amazon.eml").read_bytes())
    assert ingest_email_txn(db, txn) == "inserted"
    assert ingest_email_txn(db, txn) == "skipped"
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 1


def make_email(day: str, amount: str, merchant: str) -> bytes:
    return (
        "From: Santander Notificaciones <notificaciones@santander.com.mx>\n"
        "Subject: Compra realizada\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=utf-8\n\n"
        f"Compra realizada por ${amount} en {merchant} con su tarjeta de débito "
        f"terminación 4567 el {day} a las 10:00 h.\n"
    ).encode()


def test_email_then_pdf_merges_instead_of_double_count(db: sqlite3.Connection) -> None:
    """The dedupe contract: email row confirmed by a later PDF is upgraded in
    place (source becomes pdf, statement attached) — never duplicated."""
    email_txn = parse_email_bytes(make_email("01/06/2026", "185.50", "OXXO CONDESA"))
    assert ingest_email_txn(db, email_txn) == "inserted"

    result = ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    assert result.status == "imported"
    assert result.merged_from_email == 1
    assert result.inserted == 23  # 24 rows, one merged into the email row

    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 24
    merged = db.execute(
        "SELECT * FROM transactions WHERE round(amount*100) = -18550"
    ).fetchall()
    assert len(merged) == 1
    assert merged[0]["source"] == "pdf"
    assert merged[0]["statement_id"] is not None
    # PDF description is authoritative after the merge.
    assert merged[0]["description_raw"] == "OXXO SUC CONDESA CDMX"


def test_pdf_then_email_is_skipped(db: sqlite3.Connection) -> None:
    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    email_txn = parse_email_bytes(make_email("02/06/2026", "185.50", "OXXO CONDESA"))
    # Same amount ±2 days as the already-imported PDF row -> skip.
    assert ingest_email_txn(db, email_txn) == "skipped"
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 24


def test_sync_cycle_cursor_never_rescans(db: sqlite3.Connection) -> None:
    inbox = {
        "santander.com.mx": [
            (101, (EMAILS / "santander_compra_oxxo.eml").read_bytes()),
            (105, (EMAILS / "santander_cargo_telmex.eml").read_bytes()),
        ],
        "aexp.com": [(7, (EMAILS / "amex_pago_recibido.eml").read_bytes())],
    }
    calls: list[tuple[tuple[str, ...], int]] = []

    def fetch_fn(domains: tuple[str, ...], last_uid: int):
        calls.append((domains, last_uid))
        result = []
        for domain in domains:
            for uid, raw in inbox.get(domain, []):
                if uid > last_uid:
                    result.append((uid, raw))
        return result

    stats = sync_cycle(db, fetch_fn)
    assert stats["fetched"] == 3
    assert stats["inserted"] == 3
    assert cursor_get(db, "santander") == 105
    assert cursor_get(db, "amex") == 7

    # Second cycle: cursors advanced, nothing re-fetched, nothing re-inserted.
    stats2 = sync_cycle(db, fetch_fn)
    assert stats2["fetched"] == 0
    assert calls[-2][1] == 105 and calls[-1][1] == 7
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 3


def test_poller_without_credentials_reports_not_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api.email_poller import EmailPoller
    from api.state import STATE

    monkeypatch.delenv("GMAIL_USER", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    poller = EmailPoller(db_path=tmp_path / "p.db")
    poller.poll_once()  # one pass, no thread
    assert STATE.snapshot()["email"]["configured"] is False
