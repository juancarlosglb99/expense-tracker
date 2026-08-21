"""Render synthetic statement PDFs from statements_data.py ground truth.

Run:  .venv/bin/python tests/fixtures/make_pdfs.py
Idempotent — overwrites the committed fixture PDFs in place.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fpdf import FPDF

FIXTURES = Path(__file__).resolve().parent
sys.path.insert(0, str(FIXTURES.parent.parent))

from tests.fixtures.statements_data import (  # noqa: E402
    AMEX_STATEMENTS,
    SANTANDER_STATEMENTS,
)

PAGE_W = 612  # letter, points

# Santander movements table geometry.
SX_FECHA, SX_FOLIO, SX_DESC = 40, 88, 135
SR_DEP, SR_RET, SR_SALDO = 435, 505, 572  # right edges of amount columns


def fmt(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100:,}.{cents % 100:02d}"


class Doc(FPDF):
    def __init__(self) -> None:
        super().__init__(unit="pt", format="letter")
        self.set_auto_page_break(False)
        self.set_margin(0)

    def t(self, x: float, y: float, s: str) -> None:
        self.text(x, y, s)

    def tr(self, right: float, y: float, s: str) -> None:
        self.text(right - self.get_string_width(s), y, s)


def santander_column_header(doc: Doc, y: float) -> float:
    doc.set_font("helvetica", "B", 8)
    doc.t(SX_FECHA, y, "FECHA")
    doc.t(SX_FOLIO, y, "FOLIO")
    doc.t(SX_DESC, y, "DESCRIPCION")
    doc.tr(SR_DEP, y, "DEPOSITOS")
    doc.tr(SR_RET, y, "RETIROS")
    doc.tr(SR_SALDO, y, "SALDO")
    doc.set_font("helvetica", "", 8)
    return y + 16


def make_santander(spec: dict, out: Path) -> None:
    doc = Doc()
    doc.add_page()
    doc.set_font("helvetica", "B", 10)
    doc.t(40, 50, "BANCO SANTANDER MEXICO S.A.")
    doc.set_font("helvetica", "", 8)
    doc.t(40, 64, "INSTITUCION DE BANCA MULTIPLE, GRUPO FINANCIERO SANTANDER MEXICO")
    doc.t(40, 78, "ESTADO DE CUENTA - CUENTA SANTANDER DEBITO")
    p1, p2 = spec["period_display"]
    doc.t(40, 92, f"PERIODO DEL {p1} AL {p2}")
    doc.t(40, 106, f"NO. DE CUENTA {spec['account_display']}")
    doc.t(40, 120, f"CLABE INTERBANCARIA {spec['clabe']}")
    doc.set_font("helvetica", "B", 9)
    doc.t(40, 148, "DETALLE DE MOVIMIENTOS REALIZADOS")
    y = santander_column_header(doc, 168)

    saldo = spec["opening_balance_cents"]
    for i, row in enumerate(spec["rows"]):
        if spec["page_break_after"] is not None and i == spec["page_break_after"]:
            doc.add_page()
            y = santander_column_header(doc, 60)
        saldo += row["amount_cents"]
        doc.t(SX_FECHA, y, f"{row['day']:02d}-{spec['month_abbr']}")
        doc.t(SX_FOLIO, y, row["folio"])
        doc.t(SX_DESC, y, row["desc1"])
        amount = row["amount_cents"]
        if amount >= 0:
            doc.tr(SR_DEP, y, fmt(amount))
        else:
            doc.tr(SR_RET, y, fmt(-amount))
        doc.tr(SR_SALDO, y, fmt(saldo))
        y += 14
        if row.get("desc2"):
            doc.t(SX_DESC, y, row["desc2"])
            y += 14

    y += 20
    if y > 700:
        doc.add_page()
        y = 60
    doc.set_font("helvetica", "B", 9)
    doc.t(40, y, "RESUMEN DEL PERIODO")
    doc.set_font("helvetica", "", 8)
    dep = sum(r["amount_cents"] for r in spec["rows"] if r["amount_cents"] > 0)
    ret = -sum(r["amount_cents"] for r in spec["rows"] if r["amount_cents"] < 0)
    lines = [
        ("SALDO INICIAL DEL PERIODO", spec["opening_balance_cents"]),
        ("TOTAL DE DEPOSITOS", dep),
        ("TOTAL DE RETIROS", ret),
        ("SALDO FINAL DEL PERIODO", spec["opening_balance_cents"] + dep - ret),
    ]
    for label, value in lines:
        y += 14
        doc.t(40, y, label)
        doc.tr(320, y, f"${fmt(value)}")
    doc.output(str(out))
    print(f"wrote {out}")


# AMEX table geometry: single IMPORTE column.
AX_FECHA, AX_DESC, AR_IMPORTE = 40, 110, 500

MONTH_ABBR = {5: "MAY", 6: "JUN", 7: "JUL"}


def amex_row(doc: Doc, y: float, row: dict) -> float:
    doc.t(AX_FECHA, y, f"{row['day']:02d}-{MONTH_ABBR[row['mon']]}")
    doc.t(AX_DESC, y, row["desc1"])
    doc.tr(AR_IMPORTE, y, fmt(abs(row["amount_cents"])))
    y += 14
    if row.get("desc2"):
        doc.t(AX_DESC, y, row["desc2"])
        y += 14
    return y


def make_amex(spec: dict, out: Path) -> None:
    doc = Doc()
    doc.add_page()
    doc.set_font("helvetica", "B", 10)
    doc.t(40, 50, "AMERICAN EXPRESS MEXICO S.A. DE C.V.")
    doc.set_font("helvetica", "", 8)
    doc.t(40, 64, "ESTADO DE CUENTA - LA TARJETA AMERICAN EXPRESS")
    doc.t(40, 78, f"NO. DE TARJETA {spec['card_display']}")
    doc.t(40, 92, f"FECHA DE CORTE: {spec['cut_display']}")
    p1, p2 = spec["period_display"]
    doc.t(40, 106, f"PERIODO: DEL {p1} AL {p2}")

    pagos = sum(r["amount_cents"] for r in spec["credits"])
    cargos = -sum(r["amount_cents"] for r in spec["charges"])
    saldo_actual = spec["saldo_anterior_cents"] - pagos + cargos
    doc.set_font("helvetica", "B", 9)
    doc.t(40, 130, "RESUMEN DEL PERIODO")
    doc.set_font("helvetica", "", 8)
    for offset, (label, value) in enumerate(
        [
            ("SALDO ANTERIOR", spec["saldo_anterior_cents"]),
            ("TOTAL DE PAGOS Y CREDITOS", pagos),
            ("TOTAL DE CARGOS", cargos),
            ("SALDO ACTUAL", saldo_actual),
        ]
    ):
        y = 144 + offset * 13
        doc.t(40, y, label)
        doc.tr(320, y, f"${fmt(value)}")

    doc.set_font("helvetica", "B", 8)
    y = 214
    doc.t(AX_FECHA, y, "FECHA")
    doc.t(AX_DESC, y, "DESCRIPCION")
    doc.tr(AR_IMPORTE, y, "IMPORTE")
    doc.set_font("helvetica", "", 8)
    y += 18

    doc.set_font("helvetica", "B", 8)
    doc.t(40, y, "PAGOS Y CREDITOS")
    doc.set_font("helvetica", "", 8)
    y += 14
    for row in spec["credits"]:
        y = amex_row(doc, y, row)

    y += 8
    doc.set_font("helvetica", "B", 8)
    doc.t(40, y, "CARGOS, COMPRAS Y OTROS CARGOS")
    doc.set_font("helvetica", "", 8)
    y += 14
    for i, row in enumerate(spec["charges"]):
        if (
            spec["charges_page_break_after"] is not None
            and i == spec["charges_page_break_after"]
        ):
            # The trap: continuation page has NO banner and NO column header.
            doc.add_page()
            y = 60
        y = amex_row(doc, y, row)

    y += 20
    if y > 740:
        doc.add_page()
        y = 60
    doc.t(40, y, "FIN DEL ESTADO DE CUENTA")
    doc.output(str(out))
    print(f"wrote {out}")


def main() -> None:
    for spec in SANTANDER_STATEMENTS:
        make_santander(spec, FIXTURES / spec["filename"])
    for spec in AMEX_STATEMENTS:
        make_amex(spec, FIXTURES / spec["filename"])


if __name__ == "__main__":
    main()
