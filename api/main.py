"""Gastos API."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.db import open_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    con = open_db()
    con.close()
    yield


app = FastAPI(title="Gastos API", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "service": "gastos"}
