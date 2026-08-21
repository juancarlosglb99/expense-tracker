"""Ground truth for synthetic statement fixtures.

The PDF generator (make_pdfs.py) renders these rows; parser tests assert the
parsed output matches this module exactly and reconciles to the printed totals.
Amounts are signed cents: expenses negative, income/payments positive.
"""
from __future__ import annotations


def full_desc(row: dict) -> str:
    d2 = row.get("desc2")
    return row["desc1"] + (" " + d2 if d2 else "")


def spec_bank(spec: dict) -> str:
    return "santander" if "rows" in spec else "amex"


def spec_rows(spec: dict) -> list[tuple[str, str, int]]:
    """(iso_date, full_description, signed_cents) in document order."""
    if "rows" in spec:  # santander: one calendar month, day-only rows
        year_month = spec["period"][0][:7]
        return [
            (f"{year_month}-{r['day']:02d}", full_desc(r), r["amount_cents"])
            for r in spec["rows"]
        ]
    year = int(spec["period"][0][:4])  # amex cut cycle: per-row month
    return [
        (f"{year:04d}-{r['mon']:02d}-{r['day']:02d}", full_desc(r), r["amount_cents"])
        for r in spec["credits"] + spec["charges"]
    ]


def to_extraction_json(spec: dict) -> dict:
    """The exact JSON a perfect LLM extraction of this fixture would return."""
    rows = spec_rows(spec)
    cargos = -sum(c for _, _, c in rows if c < 0)
    abonos = sum(c for _, _, c in rows if c > 0)
    return {
        "bank": spec_bank(spec),
        "last4": spec["last4"],
        "period_start": spec["period"][0],
        "period_end": spec["period"][1],
        "printed_totals": {"cargos": cargos / 100.0, "abonos": abonos / 100.0},
        "transactions": [
            {"date": d, "description": desc, "amount": c / 100.0}
            for d, desc, c in rows
        ],
    }


def to_parsed_statement(spec: dict):
    """Build a ParsedStatement directly from ground truth (for the demo seed)."""
    from ingest.common import ParsedStatement, ParsedTransaction

    rows = spec_rows(spec)
    return ParsedStatement(
        bank=spec_bank(spec),
        kind="debit" if spec_bank(spec) == "santander" else "credit",
        last4=spec["last4"],
        period_start=spec["period"][0],
        period_end=spec["period"][1],
        transactions=[
            ParsedTransaction(date=d, description=desc, amount_cents=c)
            for d, desc, c in rows
        ],
        printed_charges_cents=-sum(c for _, _, c in rows if c < 0),
        printed_credits_cents=sum(c for _, _, c in rows if c > 0),
    )


def sum_negative(rows: list[dict]) -> int:
    return -sum(r["amount_cents"] for r in rows if r["amount_cents"] < 0)


def sum_positive(rows: list[dict]) -> int:
    return sum(r["amount_cents"] for r in rows if r["amount_cents"] > 0)


# AMEX rows are listed in document order: credits section first, then charges.
# "mon" is per-row because the cut cycle (15th..14th) spans two months.
AMEX_STATEMENTS: list[dict] = [
    {
        "id": "amex_2026_06",
        "filename": "amex_2026_06.pdf",
        "last4": "0005",
        "card_display": "XXXX-XXXXXX-X0005",
        "period": ("2026-05-15", "2026-06-14"),
        "period_display": ("15/MAY/2026", "14/JUN/2026"),
        "cut_display": "14/JUN/2026",
        "saldo_anterior_cents": 1234567,
        # Page 2 starts mid-charges with NO banner and NO column header — the
        # truncation trap. Index counts charge rows only.
        "charges_page_break_after": 16,
        "credits": [
            {"day": 20, "mon": 5, "desc1": "BONIFICACION CASHBACK", "amount_cents": 15000},
            {"day": 8, "mon": 6, "desc1": "PAGO RECIBIDO GRACIAS", "amount_cents": 800000},
        ],
        "charges": [
            {"day": 15, "mon": 5, "desc1": "AMAZON MX MARKETPLACE", "amount_cents": -45999},
            {"day": 16, "mon": 5, "desc1": "UBER EATS CDMX", "amount_cents": -23450},
            {"day": 17, "mon": 5, "desc1": "OXXO PLAZA UNIVERSIDAD", "amount_cents": -8900},
            {"day": 18, "mon": 5, "desc1": "MERCADO LIBRE MX", "amount_cents": -129900},
            {"day": 19, "mon": 5, "desc1": "NETFLIX COM", "amount_cents": -21900},
            {"day": 20, "mon": 5, "desc1": "RESTAURANTE PUJOL POLANCO", "amount_cents": -385000},
            {"day": 21, "mon": 5, "desc1": "APPLE COM BILL", "amount_cents": -12900},
            {"day": 22, "mon": 5, "desc1": "VIPS INSURGENTES", "amount_cents": -28750},
            {"day": 23, "mon": 5, "desc1": "AEROMEXICO BOLETO 1392788",
             "desc2": "VUELO MEX CUN CLASE N", "amount_cents": -589900},
            {"day": 24, "mon": 5, "desc1": "SANBORNS CAFE MADERO", "amount_cents": -19850},
            {"day": 25, "mon": 5, "desc1": "LIVERPOOL POLANCO", "amount_cents": -234567},
            {"day": 26, "mon": 5, "desc1": "UBER TRIP CDMX", "amount_cents": -8765},
            {"day": 27, "mon": 5, "desc1": "RAPPI PRO MX", "amount_cents": -9900},
            {"day": 28, "mon": 5, "desc1": "FARMACIA GUADALAJARA", "amount_cents": -15678},
            {"day": 29, "mon": 5, "desc1": "CINEPOLIS VIP SATELITE", "amount_cents": -56000},
            {"day": 30, "mon": 5, "desc1": "WALMART EXPRESS POLANCO", "amount_cents": -87654},
            {"day": 31, "mon": 5, "desc1": "SPOTIFY PREMIUM FAMILIAR", "amount_cents": -19900},
            {"day": 1, "mon": 6, "desc1": "GOOGLE ONE STORAGE", "amount_cents": -4900},
            {"day": 2, "mon": 6, "desc1": "AIRBNB HMYRSJ ESTANCIA",
             "desc2": "CDMX MEXICO", "amount_cents": -345678},
            {"day": 3, "mon": 6, "desc1": "COSTCO WHOLESALE SATELITE", "amount_cents": -198765},
            {"day": 4, "mon": 6, "desc1": "GASOLINERA SHELL ANZURES", "amount_cents": -95000},
            {"day": 5, "mon": 6, "desc1": "EL PALACIO DE HIERRO DURANGO", "amount_cents": -156789},
            {"day": 6, "mon": 6, "desc1": "CHILIS REFORMA 222", "amount_cents": -43210},
            {"day": 7, "mon": 6, "desc1": "AMAZON PRIME MX", "amount_cents": -9900},
            {"day": 9, "mon": 6, "desc1": "LA CASA DE TONO CONDESA", "amount_cents": -28900},
            {"day": 10, "mon": 6, "desc1": "PEMEX 10432 VIADUCTO", "amount_cents": -80000},
            {"day": 11, "mon": 6, "desc1": "STARBUCKS COFFEE ROMA", "amount_cents": -9850},
            {"day": 12, "mon": 6, "desc1": "SEARS PLAZA UNIVERSIDAD", "amount_cents": -67890},
        ],
        "expected_cargos_cents": 2739895,   # $27,398.95
        "expected_pagos_cents": 815000,     # $8,150.00
    },
    {
        "id": "amex_2026_07",
        "filename": "amex_2026_07.pdf",
        "last4": "0005",
        "card_display": "XXXX-XXXXXX-X0005",
        "period": ("2026-06-15", "2026-07-14"),
        "period_display": ("15/JUN/2026", "14/JUL/2026"),
        "cut_display": "14/JUL/2026",
        "saldo_anterior_cents": 3159462,
        "charges_page_break_after": None,
        "credits": [
            {"day": 8, "mon": 7, "desc1": "PAGO RECIBIDO GRACIAS", "amount_cents": 950000},
        ],
        "charges": [
            {"day": 16, "mon": 6, "desc1": "AMAZON MX MARKETPLACE", "amount_cents": -78900},
            {"day": 18, "mon": 6, "desc1": "UBER TRIP CDMX", "amount_cents": -12340},
            {"day": 20, "mon": 6, "desc1": "MERCADO LIBRE MX", "amount_cents": -45600},
            {"day": 22, "mon": 6, "desc1": "NETFLIX COM", "amount_cents": -21900},
            {"day": 24, "mon": 6, "desc1": "RESTAURANTE CONTRAMAR", "amount_cents": -156000},
            {"day": 26, "mon": 6, "desc1": "APPLE COM BILL", "amount_cents": -12900},
            {"day": 28, "mon": 6, "desc1": "SUPERAMA POLANCO", "amount_cents": -65432},
            {"day": 30, "mon": 6, "desc1": "DIDI FOOD MX", "amount_cents": -18700},
            {"day": 2, "mon": 7, "desc1": "VOLARIS BOLETO 7788", "amount_cents": -234500},
            {"day": 4, "mon": 7, "desc1": "FARMACIAS BENAVIDES CENTRO", "amount_cents": -8760},
            {"day": 6, "mon": 7, "desc1": "CINEMEX PLATINO ANTARA", "amount_cents": -52000},
            {"day": 10, "mon": 7, "desc1": "TELCEL PAGO FACTURA", "amount_cents": -68900},
        ],
        "expected_cargos_cents": 775932,    # $7,759.32
        "expected_pagos_cents": 950000,     # $9,500.00
    },
]

SANTANDER_STATEMENTS: list[dict] = [
    {
        "id": "santander_2026_06",
        "filename": "santander_2026_06.pdf",
        "last4": "4567",
        "account_display": "65-50123456-4567",
        "clabe": "014180655012345678",
        "period": ("2026-06-01", "2026-06-30"),
        "period_display": ("01/JUN/2026", "30/JUN/2026"),
        "month_abbr": "JUN",
        "opening_balance_cents": 1543210,
        "page_break_after": 14,  # rows 15+ land on page 2 (multi-page coverage)
        "rows": [
            {"day": 1, "folio": "1000001", "desc1": "NOMINA PAGO QUINCENAL EMPRESA XYZ SA DE CV", "amount_cents": 1850000},
            {"day": 1, "folio": "1000002", "desc1": "OXXO SUC CONDESA CDMX", "amount_cents": -18550},
            {"day": 2, "folio": "1000003", "desc1": "UBER TRIP CDMX", "amount_cents": -9830},
            {"day": 2, "folio": "1000004", "desc1": "STARBUCKS REFORMA 222", "amount_cents": -14200},
            {"day": 3, "folio": "1000005", "desc1": "WAL-MART SUPERCENTER 2612", "amount_cents": -124589},
            {"day": 4, "folio": "1000006", "desc1": "CFE CFEMATICO PAGO SERVICIO", "amount_cents": -89000},
            {"day": 5, "folio": "1000007", "desc1": "SPEI ENVIADO BANORTE JUAN PEREZ",
             "desc2": "REF 0012345 CONCEPTO RENTA DEPTO", "amount_cents": -750000},
            {"day": 6, "folio": "1000008", "desc1": "FARMACIA SAN PABLO POLANCO", "amount_cents": -32475},
            {"day": 7, "folio": "1000009", "desc1": "SPOTIFY MEXICO", "amount_cents": -12900},
            {"day": 8, "folio": "1000010", "desc1": "PAGO TDC AMERICAN EXPRESS SPEI",
             "desc2": "TARJETA TERMINACION 0005", "amount_cents": -800000},
            {"day": 9, "folio": "1000011", "desc1": "OXXO GAS INSURGENTES SUR", "amount_cents": -70000},
            {"day": 10, "folio": "1000012", "desc1": "RAPPI RESTAURANTES MX", "amount_cents": -28640},
            {"day": 11, "folio": "1000013", "desc1": "7-ELEVEN ROMA NORTE", "amount_cents": -9500},
            {"day": 12, "folio": "1000014", "desc1": "TELMEX RECIBO 5555555555", "amount_cents": -59900},
            {"day": 13, "folio": "1000015", "desc1": "SPEI RECIBIDO NU MEXICO MARIA LOPEZ REF 998877", "amount_cents": 235000},
            {"day": 14, "folio": "1000016", "desc1": "CINEPOLIS PERISUR", "amount_cents": -38000},
            {"day": 15, "folio": "1000017", "desc1": "UBER EATS CDMX", "amount_cents": -41290},
            {"day": 16, "folio": "1000018", "desc1": "COMISION MEMBRESIA PAQUETE", "amount_cents": -4900},
            {"day": 16, "folio": "1000019", "desc1": "IVA COMISION", "amount_cents": -784},
            {"day": 17, "folio": "1000020", "desc1": "CHEDRAUI SELECTO POLANCO", "amount_cents": -93215},
            {"day": 18, "folio": "1000021", "desc1": "PEMEX GASOLINERA 5539 CDMX", "amount_cents": -85000},
            {"day": 19, "folio": "1000022", "desc1": "DIDI RIDES MX", "amount_cents": -7650},
            {"day": 20, "folio": "1000023", "desc1": "NETFLIX COM MEXICO", "amount_cents": -21900},
            {"day": 21, "folio": "1000024", "desc1": "RETIRO CAJERO SANTANDER ATM 4402", "amount_cents": -200000},
        ],
        # Hand-computed control totals (do not derive from rows in tests that pin these).
        "expected_retiros_cents": 2512323,    # $25,123.23
        "expected_depositos_cents": 2085000,  # $20,850.00
    },
    {
        "id": "santander_2026_07",
        "filename": "santander_2026_07.pdf",
        "last4": "4567",
        "account_display": "65-50123456-4567",
        "clabe": "014180655012345678",
        "period": ("2026-07-01", "2026-07-31"),
        "period_display": ("01/JUL/2026", "31/JUL/2026"),
        "month_abbr": "JUL",
        "opening_balance_cents": 1116097,
        "page_break_after": None,
        "rows": [
            {"day": 1, "folio": "1100001", "desc1": "NOMINA PAGO QUINCENAL EMPRESA XYZ SA DE CV", "amount_cents": 1850000},
            {"day": 2, "folio": "1100002", "desc1": "SORIANA HIPER MIRAMONTES", "amount_cents": -87340},
            {"day": 3, "folio": "1100003", "desc1": "IZZI PAGO SERVICIO INTERNET", "amount_cents": -64900},
            {"day": 4, "folio": "1100004", "desc1": "OXXO SUC NARVARTE", "amount_cents": -21500},
            {"day": 5, "folio": "1100005", "desc1": "COSTCO WHOLESALE MEXICO", "amount_cents": -215678},
            {"day": 6, "folio": "1100006", "desc1": "TOTALPLAY DOMICILIACION", "amount_cents": -89900},
            {"day": 7, "folio": "1100007", "desc1": "FARMACIAS DEL AHORRO INSURGENTES", "amount_cents": -18925},
            {"day": 8, "folio": "1100008", "desc1": "PAGO TDC AMERICAN EXPRESS SPEI",
             "desc2": "TARJETA TERMINACION 0005", "amount_cents": -950000},
            {"day": 9, "folio": "1100009", "desc1": "UBER TRIP CDMX", "amount_cents": -12450},
            {"day": 10, "folio": "1100010", "desc1": "LA COMER INSURGENTES", "amount_cents": -67890},
            {"day": 11, "folio": "1100011", "desc1": "AT&T PAGO EQUIPO Y SERVICIO", "amount_cents": -49900},
            {"day": 12, "folio": "1100012", "desc1": "GASOLINERA BP SATELITE", "amount_cents": -92000},
            {"day": 13, "folio": "1100013", "desc1": "SPEI RECIBIDO BBVA CARLOS RUIZ REF 445566", "amount_cents": 120000},
            {"day": 14, "folio": "1100014", "desc1": "CINEMEX WTC", "amount_cents": -29800},
            {"day": 15, "folio": "1100015", "desc1": "RAPPI PRO MEMBRESIA", "amount_cents": -19900},
            {"day": 16, "folio": "1100016", "desc1": "RETIRO CAJERO SANTANDER ATM 1101", "amount_cents": -150000},
        ],
        "expected_retiros_cents": 1870183,    # $18,701.83
        "expected_depositos_cents": 1970000,  # $19,700.00
    },
]
