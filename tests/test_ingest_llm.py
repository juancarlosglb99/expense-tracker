"""Pipeline integration over the sample statements with extraction mocked
(fake_claude): dedupe, categorization, transfers, email merge — no live CLI."""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from ingest.emails import ParsedEmailTxn, cursor_get, ingest_email_txn, sync_cycle
from ingest.pipeline import ingest_dir, ingest_pdf
from tests.conftest import FIXTURES
from tests.fixtures.statements_data import AMEX_STATEMENTS, SANTANDER_STATEMENTS


def test_ingest_all_samples(db: sqlite3.Connection, fake_claude, tmp_path: Path) -> None:
    for spec in SANTANDER_STATEMENTS + AMEX_STATEMENTS:
        shutil.copy(FIXTURES / spec["filename"], tmp_path / spec["filename"])
    results = ingest_dir(db, tmp_path)
    assert [r.status for r in results] == ["imported"] * 4
    assert {r.bank for r in results} == {"santander", "amex"}

    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 83
    assert db.execute("SELECT count(*) c FROM accounts").fetchone()["c"] == 2
    assert db.execute("SELECT count(*) c FROM statements").fetchone()["c"] == 4
    assert db.execute("SELECT count(*) c FROM extractions").fetchone()["c"] == 4
    # Everything categorized; the card-payment legs are internal transfers.
    assert (
        db.execute(
            "SELECT count(*) c FROM transactions WHERE category_id IS NULL"
        ).fetchone()["c"]
        == 0
    )
    legs = db.execute(
        "SELECT c.name FROM transactions t JOIN categories c ON c.id=t.category_id"
        " WHERE abs(round(t.amount*100)) = 800000"
    ).fetchall()
    assert [r["name"] for r in legs] == ["Transferencia interna"] * 2


def test_same_pdf_twice_is_noop_without_reextraction(
    db: sqlite3.Connection, fake_claude
) -> None:
    first = ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")
    assert first.status == "imported" and first.inserted == 30
    calls_after_first = len(fake_claude)

    second = ingest_pdf(db, FIXTURES / "amex_2026_06.pdf")
    assert second.status == "duplicate"
    assert len(fake_claude) == calls_after_first  # statement sha short-circuits
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 30


def test_renamed_copy_is_still_duplicate(
    db: sqlite3.Connection, fake_claude, tmp_path: Path
) -> None:
    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    renamed = tmp_path / "renombrado.pdf"
    shutil.copy(FIXTURES / "santander_2026_06.pdf", renamed)
    assert ingest_pdf(db, renamed).status == "duplicate"


def test_email_then_pdf_merges_instead_of_double_count(
    db: sqlite3.Connection, fake_claude
) -> None:
    email_txn = ParsedEmailTxn(
        bank="santander", last4="4567", date="2026-06-01",
        description="OXXO CONDESA", amount_cents=-18550,
    )
    assert ingest_email_txn(db, email_txn) == "inserted"

    result = ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    assert result.status == "imported"
    assert result.merged_from_email == 1
    assert result.inserted == 23

    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 24
    merged = db.execute(
        "SELECT * FROM transactions WHERE round(amount*100) = -18550"
    ).fetchall()
    assert len(merged) == 1
    assert merged[0]["source"] == "pdf"
    assert merged[0]["statement_id"] is not None
    assert merged[0]["description_raw"] == "OXXO SUC CONDESA CDMX"  # PDF authoritative


def test_pdf_then_email_is_skipped(db: sqlite3.Connection, fake_claude) -> None:
    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    late_email = ParsedEmailTxn(
        bank="santander", last4="4567", date="2026-06-02",
        description="OXXO CONDESA", amount_cents=-18550,
    )
    assert ingest_email_txn(db, late_email) == "skipped"
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 24


def test_sync_cycle_uses_llm_extraction_and_cursor(
    db: sqlite3.Connection, monkeypatch
) -> None:
    """sync_cycle batches raw emails through llm.extract_emails and never
    re-scans below the UID cursor. Extraction itself is mocked at the llm seam
    (the prompt/batching contract is covered in test_llm.py)."""
    import ingest.emails as emails_mod

    eml_dir = FIXTURES / "emails"
    inbox = {
        "santander.com.mx": [
            (101, (eml_dir / "santander_compra_oxxo.eml").read_bytes()),
            (105, (eml_dir / "santander_cargo_telmex.eml").read_bytes()),
        ],
        "aexp.com": [(7, (eml_dir / "amex_pago_recibido.eml").read_bytes())],
    }
    canned = {
        "santander_compra_oxxo": {"bank": "santander", "last4": "4567", "date": "2026-08-15",
                                  "description": "OXXO CONDESA CDMX", "amount_cents": -43250},
        "santander_cargo_telmex": {"bank": "santander", "last4": "4567", "date": "2026-08-17",
                                   "description": "TELMEX DOMICILIACION", "amount_cents": -59900},
        "amex_pago_recibido": {"bank": "amex", "last4": "0005", "date": "2026-08-19",
                               "description": "PAGO RECIBIDO GRACIAS", "amount_cents": 450000},
    }

    def fake_extract_emails(con, items):
        out = {}
        for sha, body in items:
            for marker, entry in canned.items():
                needle = entry["description"].split()[0]
                if needle in body.upper().replace("Ó", "O"):
                    out[sha] = dict(entry)
                    break
            else:
                out[sha] = None
        return out

    monkeypatch.setattr(emails_mod.llm, "extract_emails", fake_extract_emails)

    calls: list[tuple[tuple[str, ...], int]] = []

    def fetch_fn(domains, last_uid):
        calls.append((domains, last_uid))
        result = []
        for domain in domains:
            for uid, raw in inbox.get(domain, []):
                if uid > last_uid:
                    result.append((uid, raw))
        return result

    stats = sync_cycle(db, fetch_fn)
    assert stats["fetched"] == 3 and stats["inserted"] == 3
    assert cursor_get(db, "santander") == 105
    assert cursor_get(db, "amex") == 7

    stats2 = sync_cycle(db, fetch_fn)
    assert stats2["fetched"] == 0
    assert calls[-2][1] == 105 and calls[-1][1] == 7
    assert db.execute("SELECT count(*) c FROM transactions").fetchone()["c"] == 3


def test_llm_categorize_pass_creates_rules_per_merchant(
    db: sqlite3.Connection, fake_claude, monkeypatch
) -> None:
    """The CLI pass over Sin categoría rows inserts a category_rules row per
    resolved merchant and re-applies rules — mocked at the run_claude seam."""
    import json as jsonlib

    import ingest.llm as llm

    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    from ingest.categorize import sin_categoria_id

    sid = sin_categoria_id(db)
    before = db.execute(
        "SELECT count(*) c FROM transactions WHERE category_id=?", (sid,)
    ).fetchone()["c"]
    assert before == 2  # RETIRO CAJERO + SPEI ENVIADO (rent)

    def fake_categorize_run(prompt: str, model: str, max_turns: int, timeout: int) -> str:
        assert "RETIRO CAJERO SANTANDER ATM 4402" in prompt
        assert '"pattern"' in prompt
        return jsonlib.dumps(
            [
                {"pattern": "RETIRO CAJERO", "category": "Comisiones bancarias"},
                {"pattern": "SPEI ENVIADO BANORTE", "category": "Servicios"},
            ]
        )

    monkeypatch.setattr(llm, "run_claude", fake_categorize_run)
    stats = llm.llm_categorize_uncategorized(db)
    assert stats == {"merchants": 2, "rules_created": 2, "rows_categorized": 2}

    assert (
        db.execute(
            "SELECT count(*) c FROM transactions WHERE category_id=?", (sid,)
        ).fetchone()["c"]
        == 0
    )
    rule = db.execute(
        "SELECT r.priority, r.match_kind, c.name FROM category_rules r"
        " JOIN categories c ON c.id=r.category_id WHERE r.pattern='RETIRO CAJERO'"
    ).fetchone()
    assert (rule["priority"], rule["match_kind"], rule["name"]) == (
        70,
        "contains",
        "Comisiones bancarias",
    )
    # Idempotent: same answers again create no duplicate rules.
    stats2 = llm.llm_categorize_uncategorized(db)
    assert stats2 == {"merchants": 0, "rules_created": 0, "rows_categorized": 0}


def test_non_bank_sender_never_reaches_extraction(
    db: sqlite3.Connection, monkeypatch
) -> None:
    import ingest.emails as emails_mod
    from ingest.emails import extract_email_txns

    def boom(con, items):
        raise AssertionError("spam must not be sent for extraction")

    monkeypatch.setattr(emails_mod.llm, "extract_emails", boom)
    spam = b"From: promo@banco-falso.mx\nSubject: GANA UN VIAJE\n\nCargo por $9,999.99"
    assert extract_email_txns(db, [spam]) == [None]
