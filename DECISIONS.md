# Gastos — Decisions

Ambiguities resolved autonomously. Newest at the bottom.

- 2026-08-21 · `~/hilo` does not exist in this environment. Parsers (Santander PDF, AMEX PDF, bank emails) are written from scratch, deliberately encoding the three known hilo bugs as first-class test cases: AMEX statements truncating across page breaks, Santander statements being misidentified as other banks (detection is content-marker based, never filename), and the income sign convention (expenses negative, income/payments positive).
