# Gastos

Dashboard local de gastos personales — Santander México (débito) + American Express México (crédito).

## Instalación (una sola vez)

```sh
./scripts/install-mac.sh
```

Eso construye todo, deja el servidor corriendo en segundo plano (arranca al iniciar
sesión y se reinicia solo) y crea **Gastos.app** en Aplicaciones.

## Uso diario

1. Abre **Gastos.app** (o la URL que imprimió el instalador).
2. Sube tus estados de cuenta PDF en la página **Importar** — o suéltalos en
   `~/Documents/Gastos/inbox` y se importan solos.
3. **Análisis** desglosa tu gasto (tendencias, comercios, ritmo del mes) y en
   **Presupuesto** fijas límites por categoría y tu meta de ahorro mensual.

Cada estado debe cuadrar al centavo con sus totales impresos o el import se rechaza;
re-importar el mismo PDF nunca duplica nada. Requisitos: macOS con Node 20+ y Claude Code con sesión iniciada (`claude` en el PATH);
Python se resuelve solo (usa 3.11+ si existe, o instala `uv` automáticamente).
Gmail opcional: pasos en `BLOCKED.md`.
