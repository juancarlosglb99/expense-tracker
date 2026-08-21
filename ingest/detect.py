"""Bank detection from PDF content — never from filename.

Known trap (inherited from hilo): movement text lies. A Santander statement
contains "PAGO TDC AMERICAN EXPRESS" rows and an AMEX statement can list
"PAGO RECIBIDO BANCO SANTANDER". Detection therefore only trusts the issuer
header block (top lines of page 1), falling back to structural markers unique
to each template.
"""
from __future__ import annotations

from ingest.common import ParseError, strip_accents
from ingest.pdftext import extract_lines, full_text

HEADER_LINES = 8  # issuer name lives in the top block of page 1


class DetectError(ParseError):
    pass


def detect_bank(path: str) -> str:
    """Return 'santander' or 'amex'. Raises DetectError when ambiguous."""
    lines = extract_lines(path)
    if not lines:
        raise DetectError(f"detect: no text in {path}")

    first_page = [l for l in lines if l.page_index == 0]
    header = strip_accents(
        "\n".join(l.text for l in first_page[:HEADER_LINES]).upper()
    )
    if "BANCO SANTANDER" in header:
        return "santander"
    if "AMERICAN EXPRESS" in header:
        return "amex"

    # Fallback: structural markers unique to each statement template.
    text = strip_accents(full_text(lines).upper())
    santander_score = sum(
        marker in text
        for marker in ("TOTAL DE RETIROS", "DETALLE DE MOVIMIENTOS", "NO. DE CUENTA")
    )
    amex_score = sum(
        marker in text
        for marker in ("PAGOS Y CREDITOS", "NO. DE TARJETA", "TOTAL DE CARGOS")
    )
    if santander_score > amex_score:
        return "santander"
    if amex_score > santander_score:
        return "amex"
    raise DetectError(f"detect: cannot identify bank for {path}")
