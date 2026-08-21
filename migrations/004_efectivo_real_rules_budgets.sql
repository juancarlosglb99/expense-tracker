-- Learned from real statements + budgeting schema.
--
-- 1) Category "Efectivo" (ATM/cash withdrawals deserve their own bucket).
-- 2) Rules for real-world wording the generic seeds missed:
--    - AMEX card payments: "GRACIAS POR SU PAGO EN LINEA" (AMEX side) and
--      Santander direct debits carrying American Express's RFC AEC810901298 —
--      both are Transferencia interna, never spend/income.
--    - Santander deposits print "ABONO TRANSFERENCIA ..." -> Ingresos.
--    - Chargeback credits "CREDITO POR CARGO ..." -> Ingresos.
--    - Restaurant rows often abbreviate to "REST " -> \bREST\b heuristic.
-- 3) budgets + settings tables for the Presupuesto page.

INSERT INTO categories (name, icon, color) VALUES ('Efectivo', '💵', '#a8a29e');

INSERT INTO category_rules (pattern, category_id, priority, match_kind) VALUES
  ('GRACIAS POR SU PAGO',  (SELECT id FROM categories WHERE name='Transferencia interna'), 5,  'contains'),
  ('RFC AEC810901298',     (SELECT id FROM categories WHERE name='Transferencia interna'), 5,  'contains'),
  ('ABONO TRANSFERENCIA',  (SELECT id FROM categories WHERE name='Ingresos'),              10, 'contains'),
  ('CREDITO POR CARGO',    (SELECT id FROM categories WHERE name='Ingresos'),              10, 'contains'),
  ('DISP ATM',             (SELECT id FROM categories WHERE name='Efectivo'),              20, 'contains'),
  ('RETIRO CAJERO',        (SELECT id FROM categories WHERE name='Efectivo'),              20, 'contains'),
  ('RETIRO EFECTIVO',      (SELECT id FROM categories WHERE name='Efectivo'),              20, 'contains'),
  ('APPLE MEXICO',         (SELECT id FROM categories WHERE name='Compras'),               43, 'contains'),
  ('VIAGOGO',              (SELECT id FROM categories WHERE name='Entretenimiento'),       55, 'contains'),
  ('\bREST\b',             (SELECT id FROM categories WHERE name='Restaurantes'),          78, 'regex');

-- Monthly budget per category (positive cents). One row per category.
CREATE TABLE budgets (
  id            INTEGER PRIMARY KEY,
  category_id   INTEGER NOT NULL UNIQUE REFERENCES categories(id),
  monthly_cents INTEGER NOT NULL CHECK (monthly_cents >= 0)
);

-- Small key/value store (e.g. savings_goal_cents).
CREATE TABLE settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
