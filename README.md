# Gastos

Dashboard local de gastos personales — Santander México (débito) + American Express México (crédito).
Extracción de estados de cuenta PDF y alertas de Gmail con el CLI de Claude Code (sin SDK, sin API
key); SQLite, FastAPI, React.

## Setup

Requisitos: Python 3.12, Node 20+, y Claude Code instalado y con sesión iniciada (`claude` en el PATH).

```sh
make dev        # instala todo y arranca API :8000 + dashboard http://localhost:5173
```

- Suelta tus PDFs en `inbox/pdf/` (o arrástralos a la página **Importar**); banco y movimientos se
  extraen con `claude` (haiku → reintento con la discrepancia exacta → sonnet) y cada estado debe
  cuadrar al centavo con sus totales impresos o el import se rechaza. Nada se procesa dos veces
  (caché por sha256 + dedupe de estados y movimientos).
- Gmail (opcional): `cp .env.example .env` + app password — pasos exactos en `BLOCKED.md`.
- `make ingest` re-procesa el inbox; `make test` corre la suite (extracción simulada, sin CLI);
  `make verify` valida todo end-to-end con datos de muestra deterministas
  (Playwright: `cd web && npx playwright install chromium` si no tienes el Chromium preinstalado).
