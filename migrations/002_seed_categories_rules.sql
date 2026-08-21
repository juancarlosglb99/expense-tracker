-- Seed categories and merchant rules. Patterns match against description_clean:
-- UPPERCASE, accents stripped, non-alphanumerics collapsed to single spaces
-- (so "AT&T" -> "AT T", "7-ELEVEN" -> "7 ELEVEN", "WAL-MART" -> "WAL MART").
-- Lower priority = matched first.

INSERT INTO categories (name, icon, color) VALUES
  ('Alimentos y súper',     '🛒', '#34d399'),
  ('Restaurantes',          '🌮', '#f59e0b'),
  ('Transporte',            '🚕', '#60a5fa'),
  ('Gasolina',              '⛽', '#f97316'),
  ('Servicios',             '💡', '#a78bfa'),
  ('Suscripciones',         '📺', '#f472b6'),
  ('Salud',                 '💊', '#fb7185'),
  ('Entretenimiento',       '🎬', '#22d3ee'),
  ('Compras',               '🛍️', '#c084fc'),
  ('Viajes',                '✈️', '#38bdf8'),
  ('Comisiones bancarias',  '🏦', '#94a3b8'),
  ('Transferencia interna', '🔁', '#64748b'),
  ('Ingresos',              '💰', '#4ade80'),
  ('Sin categoría',         '❔', '#6b7280');

INSERT INTO category_rules (pattern, category_id, priority, match_kind) VALUES
  -- Internal transfers (own credit-card payments) — must win over everything.
  ('PAGO TDC',            (SELECT id FROM categories WHERE name='Transferencia interna'), 5, 'contains'),
  ('PAGO TARJETA',        (SELECT id FROM categories WHERE name='Transferencia interna'), 5, 'contains'),
  ('PAGO RECIBIDO',       (SELECT id FROM categories WHERE name='Transferencia interna'), 5, 'contains'),
  ('TRASPASO A CUENTA PROPIA', (SELECT id FROM categories WHERE name='Transferencia interna'), 5, 'contains'),

  -- Income.
  ('NOMINA',              (SELECT id FROM categories WHERE name='Ingresos'), 10, 'contains'),
  ('SPEI RECIBIDO',       (SELECT id FROM categories WHERE name='Ingresos'), 10, 'contains'),
  ('DEPOSITO EFECTIVO',   (SELECT id FROM categories WHERE name='Ingresos'), 10, 'contains'),
  ('BONIFICACION',        (SELECT id FROM categories WHERE name='Ingresos'), 10, 'contains'),
  ('DEVOLUCION',          (SELECT id FROM categories WHERE name='Ingresos'), 10, 'contains'),

  -- Bank fees & interest.
  ('IVA COMISION',        (SELECT id FROM categories WHERE name='Comisiones bancarias'), 14, 'contains'),
  ('COMISION',            (SELECT id FROM categories WHERE name='Comisiones bancarias'), 15, 'contains'),
  ('INTERESES',           (SELECT id FROM categories WHERE name='Comisiones bancarias'), 15, 'contains'),
  ('ANUALIDAD',           (SELECT id FROM categories WHERE name='Comisiones bancarias'), 15, 'contains'),
  ('MANEJO DE CUENTA',    (SELECT id FROM categories WHERE name='Comisiones bancarias'), 15, 'contains'),

  -- Fuel (before OXXO / COSTCO general rules).
  ('OXXO GAS',            (SELECT id FROM categories WHERE name='Gasolina'), 10, 'contains'),
  ('COSTCO GAS',          (SELECT id FROM categories WHERE name='Gasolina'), 10, 'contains'),
  ('PEMEX',               (SELECT id FROM categories WHERE name='Gasolina'), 12, 'contains'),
  ('GASOLINERA',          (SELECT id FROM categories WHERE name='Gasolina'), 12, 'contains'),
  ('\bSHELL\b',           (SELECT id FROM categories WHERE name='Gasolina'), 15, 'regex'),
  ('ESTACION DE SERVICIO',(SELECT id FROM categories WHERE name='Gasolina'), 15, 'contains'),

  -- Groceries & convenience.
  ('OXXO',                (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('7 ELEVEN',            (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('WALMART',             (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('WAL MART',            (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('BODEGA AURRERA',      (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('SORIANA',             (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('CHEDRAUI',            (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('LA COMER',            (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('SUPERAMA',            (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('SAMS CLUB',           (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('CITY MARKET',         (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('FRESKO',              (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'contains'),
  ('\bHEB\b',             (SELECT id FROM categories WHERE name='Alimentos y súper'), 20, 'regex'),
  ('COSTCO',              (SELECT id FROM categories WHERE name='Alimentos y súper'), 22, 'contains'),

  -- Delivery & restaurants (delivery apps before ride apps).
  ('UBER EATS',           (SELECT id FROM categories WHERE name='Restaurantes'), 25, 'contains'),
  ('DIDI FOOD',           (SELECT id FROM categories WHERE name='Restaurantes'), 25, 'contains'),
  ('RAPPI PRO',           (SELECT id FROM categories WHERE name='Suscripciones'), 26, 'contains'),
  ('RAPPI',               (SELECT id FROM categories WHERE name='Restaurantes'), 28, 'contains'),
  ('VIPS',                (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('SANBORNS',            (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('TOKS',                (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('STARBUCKS',           (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('MCDONALDS',           (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('BURGER KING',         (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('\bKFC\b',             (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'regex'),
  ('DOMINOS',             (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('CHILIS',              (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('CONTRAMAR',           (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),
  ('LA CASA DE TONO',     (SELECT id FROM categories WHERE name='Restaurantes'), 30, 'contains'),

  -- Ride hailing / transport.
  ('UBER TRIP',           (SELECT id FROM categories WHERE name='Transporte'), 35, 'contains'),
  ('UBER',                (SELECT id FROM categories WHERE name='Transporte'), 36, 'contains'),
  ('DIDI',                (SELECT id FROM categories WHERE name='Transporte'), 36, 'contains'),
  ('CABIFY',              (SELECT id FROM categories WHERE name='Transporte'), 35, 'contains'),
  ('ECOBICI',             (SELECT id FROM categories WHERE name='Transporte'), 35, 'contains'),

  -- Utilities & telecom.
  ('\bCFE\b',             (SELECT id FROM categories WHERE name='Servicios'), 40, 'regex'),
  ('TELMEX',              (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('\bIZZI\b',            (SELECT id FROM categories WHERE name='Servicios'), 40, 'regex'),
  ('TOTALPLAY',           (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('TELCEL',              (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('AT T',                (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('MEGACABLE',           (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('SACMEX',              (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('GAS NATURAL',         (SELECT id FROM categories WHERE name='Servicios'), 40, 'contains'),
  ('\bSKY\b',             (SELECT id FROM categories WHERE name='Servicios'), 40, 'regex'),
  ('\bSAT\b',             (SELECT id FROM categories WHERE name='Servicios'), 40, 'regex'),

  -- Subscriptions.
  ('AMAZON PRIME',        (SELECT id FROM categories WHERE name='Suscripciones'), 44, 'contains'),
  ('SPOTIFY',             (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('NETFLIX',             (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('APPLE COM',           (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('ITUNES',              (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('GOOGLE ONE',          (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('GOOGLE YOUTUBE',      (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('DISNEY PLUS',         (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),
  ('\bHBO\b',             (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'regex'),
  ('PARAMOUNT',           (SELECT id FROM categories WHERE name='Suscripciones'), 45, 'contains'),

  -- Health.
  ('FARMACIA',            (SELECT id FROM categories WHERE name='Salud'), 50, 'contains'),
  ('SAN PABLO',           (SELECT id FROM categories WHERE name='Salud'), 48, 'contains'),
  ('BENAVIDES',           (SELECT id FROM categories WHERE name='Salud'), 48, 'contains'),
  ('DEL AHORRO',          (SELECT id FROM categories WHERE name='Salud'), 48, 'contains'),
  ('HOSPITAL',            (SELECT id FROM categories WHERE name='Salud'), 50, 'contains'),
  ('LABORATORIO',         (SELECT id FROM categories WHERE name='Salud'), 50, 'contains'),
  ('SALUD DIGNA',         (SELECT id FROM categories WHERE name='Salud'), 50, 'contains'),
  ('DENTAL',              (SELECT id FROM categories WHERE name='Salud'), 50, 'contains'),

  -- Entertainment.
  ('CINEPOLIS',           (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),
  ('CINEMEX',             (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),
  ('TICKETMASTER',        (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),
  ('XBOX',                (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),
  ('PLAYSTATION',         (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),
  ('\bSTEAM\b',           (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'regex'),
  ('NINTENDO',            (SELECT id FROM categories WHERE name='Entretenimiento'), 55, 'contains'),

  -- Shopping.
  ('AMAZON',              (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('MERCADO LIBRE',       (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('MERCADOPAGO',         (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('LIVERPOOL',           (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('PALACIO DE HIERRO',   (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('SEARS',               (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('COPPEL',              (SELECT id FROM categories WHERE name='Compras'), 60, 'contains'),
  ('\bZARA\b',            (SELECT id FROM categories WHERE name='Compras'), 60, 'regex'),
  ('\bH M\b',             (SELECT id FROM categories WHERE name='Compras'), 60, 'regex'),
  ('\bNIKE\b',            (SELECT id FROM categories WHERE name='Compras'), 60, 'regex'),

  -- Travel.
  ('AEROMEXICO',          (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('VOLARIS',             (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('VIVA AEROBUS',        (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('AIRBNB',              (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('HOTEL',               (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('BOOKING',             (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('EXPEDIA',             (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),
  ('MARRIOTT',            (SELECT id FROM categories WHERE name='Viajes'), 65, 'contains'),

  -- Broad heuristics — last resort before Sin categoría.
  ('RESTAURANTE',         (SELECT id FROM categories WHERE name='Restaurantes'), 80, 'contains'),
  ('TAQUERIA',            (SELECT id FROM categories WHERE name='Restaurantes'), 80, 'contains'),
  ('\bCAFE\b',            (SELECT id FROM categories WHERE name='Restaurantes'), 80, 'regex'),
  ('MEMBRESIA',           (SELECT id FROM categories WHERE name='Suscripciones'), 85, 'contains');
