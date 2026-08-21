# Gastos

Dashboard local de gastos personales — Santander México (débito) + American Express México (crédito).
Parsers deterministas de estados de cuenta PDF, alertas de Gmail vía IMAP (opcional), SQLite, FastAPI, React.

## Setup

Requisitos: Python 3.12 y Node 20+ (`uv` opcional, acelera la instalación).

```sh
make dev        # instala todo y arranca API :8000 + dashboard http://localhost:5173
```

- Suelta tus PDFs en `inbox/pdf/` (o arrástralos a la página **Importar**); el banco se detecta del contenido.
- Gmail (opcional): `cp .env.example .env`, crea un app password (pasos exactos en `BLOCKED.md`) y reinicia.
- `make ingest` re-procesa el inbox; `make test` corre la suite; `make verify` valida todo end-to-end
  (si no tienes el Chromium preinstalado: `cd web && npx playwright install chromium`).

La base vive en `data/gastos.db` y se migra sola. Re-importar el mismo PDF nunca duplica. Cada estado
de cuenta debe cuadrar al centavo con sus totales impresos o el import se rechaza con el detalle.
