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

from tests.fixtures.statements_data import SANTANDER_STATEMENTS  # noqa: E402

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


def main() -> None:
    for spec in SANTANDER_STATEMENTS:
        make_santander(spec, FIXTURES / spec["filename"])


if __name__ == "__main__":
    main()
