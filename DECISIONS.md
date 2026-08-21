# Gastos — Decisions

Ambiguities resolved autonomously. Newest at the bottom.

- 2026-08-21 · Fixture strategy: ground truth lives in `tests/fixtures/statements_data.py` (signed cents); `make_pdfs.py` renders realistic PDFs from it with fpdf2 (committed); tests parse the PDFs through the real pdfplumber path and assert row-by-row equality plus to-the-cent reconciliation against the printed period totals. Hand-computed literal totals are pinned in tests so a shared generator+parser bug cannot self-confirm. All money math is integer cents; floats only at the DB/API boundary (schema fixes `amount REAL`).
- 2026-08-21 · Statement amount columns (DEPOSITOS/RETIROS/SALDO) are classified positionally: each numeric token is assigned to the nearest column-header x-center from pdfplumber word coordinates. Folio tokens are excluded from descriptions by column position, not by pattern (descriptions legally contain digit runs like "ATM 4402").
- 2026-08-21 · `~/hilo` does not exist in this environment. Parsers (Santander PDF, AMEX PDF, bank emails) are written from scratch, deliberately encoding the three known hilo bugs as first-class test cases: AMEX statements truncating across page breaks, Santander statements being misidentified as other banks (detection is content-marker based, never filename), and the income sign convention (expenses negative, income/payments positive).
