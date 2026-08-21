from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from ingest.categorize import backfill, categorize, load_rules, match_category, sin_categoria_id
from ingest.common import clean_description
from ingest.pipeline import ingest_pdf

FIXTURES = Path(__file__).parent / "fixtures"


def category_name(db: sqlite3.Connection, category_id: int) -> str:
    return db.execute(
        "SELECT name FROM categories WHERE id=?", (category_id,)
    ).fetchone()["name"]


def resolve(db: sqlite3.Connection, description: str) -> str:
    rules = load_rules(db)
    return category_name(db, categorize(db, rules, clean_description(description)))


def test_seed_has_15_categories_and_60_plus_rules(db: sqlite3.Connection) -> None:
    assert db.execute("SELECT count(*) c FROM categories").fetchone()["c"] == 15
    assert db.execute("SELECT count(*) c FROM category_rules").fetchone()["c"] >= 60


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("OXXO SUC CONDESA CDMX", "Alimentos y súper"),
        ("OXXO GAS INSURGENTES SUR", "Gasolina"),          # OXXO GAS beats OXXO
        ("UBER TRIP CDMX", "Transporte"),
        ("UBER EATS CDMX", "Restaurantes"),                # UBER EATS beats UBER
        ("DIDI RIDES MX", "Transporte"),
        ("DIDI FOOD MX", "Restaurantes"),
        ("RAPPI PRO MEMBRESIA", "Suscripciones"),          # RAPPI PRO beats RAPPI
        ("RAPPI RESTAURANTES MX", "Restaurantes"),
        ("PAGO TDC AMERICAN EXPRESS SPEI TARJETA TERMINACION 0005", "Transferencia interna"),
        ("PAGO RECIBIDO GRACIAS", "Transferencia interna"),
        ("NOMINA PAGO QUINCENAL EMPRESA XYZ SA DE CV", "Ingresos"),
        ("SPEI RECIBIDO NU MEXICO MARIA LOPEZ REF 998877", "Ingresos"),
        ("CFE CFEMATICO PAGO SERVICIO", "Servicios"),      # regex \bCFE\b
        ("AT&T PAGO EQUIPO Y SERVICIO", "Servicios"),      # cleans to "AT T"
        ("7-ELEVEN ROMA NORTE", "Alimentos y súper"),      # cleans to "7 ELEVEN"
        ("WAL-MART SUPERCENTER 2612", "Alimentos y súper"),
        ("AMAZON PRIME MX", "Suscripciones"),              # beats AMAZON -> Compras
        ("AMAZON MX MARKETPLACE", "Compras"),
        ("COMISION MEMBRESIA PAQUETE", "Comisiones bancarias"),  # COMISION beats MEMBRESIA
        ("FARMACIAS DEL AHORRO INSURGENTES", "Salud"),
        ("RESTAURANTE PUJOL POLANCO", "Restaurantes"),     # heuristic
        ("AEROMEXICO BOLETO 1392788 VUELO MEX CUN CLASE N", "Viajes"),
        ("RETIRO CAJERO SANTANDER ATM 4402", "Efectivo"),
        ("DISP ATM AJENO TAID DEBITO", "Efectivo"),
        ("GRACIAS POR SU PAGO EN LINEA", "Transferencia interna"),
        ("DOMICILIACION PAGO SERVICIO 0976425 RFC AEC810901298 AMERICAN", "Transferencia interna"),
        ("ABONO TRANSFERENCIA ENLACE ANTICIPO UTILIDAD", "Ingresos"),
        ("REST CELKA CIUDAD DE MEX", "Restaurantes"),
        ("SPEI ENVIADO BANORTE JUAN PEREZ REF 0012345 CONCEPTO RENTA DEPTO", "Sin categoría"),
    ],
)
def test_rule_engine_resolution(db: sqlite3.Connection, description: str, expected: str) -> None:
    assert resolve(db, description) == expected


def test_cafe_regex_does_not_match_inside_words(db: sqlite3.Connection) -> None:
    rules = load_rules(db)
    # "CAFETERIA" must not be caught by the \bCAFE\b heuristic.
    match = match_category(rules, clean_description("LA CAFETALERA SA"))
    names = None if match is None else category_name(db, match)
    assert names != "Restaurantes" or match is None


def test_bad_user_regex_never_breaks_matching(db: sqlite3.Connection) -> None:
    db.execute(
        "INSERT INTO category_rules(pattern, category_id, priority, match_kind)"
        " VALUES ('[unclosed', (SELECT id FROM categories WHERE name='Compras'), 1, 'regex')"
    )
    assert resolve(db, "OXXO SUC CONDESA CDMX") == "Alimentos y súper"


def test_ingest_categorizes_everything(db: sqlite3.Connection, fake_claude) -> None:
    ingest_pdf(db, FIXTURES / "santander_2026_06.pdf")
    nulls = db.execute(
        "SELECT count(*) c FROM transactions WHERE category_id IS NULL"
    ).fetchone()["c"]
    assert nulls == 0
    uncategorized = db.execute(
        "SELECT count(*) c FROM transactions WHERE category_id=?",
        (sin_categoria_id(db),),
    ).fetchone()["c"]
    # June: only SPEI ENVIADO (rent) has no rule — cash goes to Efectivo now.
    assert uncategorized == 1


def test_backfill_categorizes_null_rows(db: sqlite3.Connection) -> None:
    from ingest.pipeline import insert_transaction, upsert_account

    account_id = upsert_account(db, "santander", "debit", "4567")
    insert_transaction(
        db, account_id, "santander", "4567",
        source="pdf", date="2026-06-01",
        description_raw="OXXO SUC ESCANDON", amount_cents=-5000,
    )
    assert backfill(db) == 1
    row = db.execute("SELECT category_id FROM transactions").fetchone()
    assert category_name(db, row["category_id"]) == "Alimentos y súper"
