"""Algomer API (FastAPI) — TDD §4, §6.

Stateless HTTP layer over the backtest + market-data services. User auth is
delegated to Supabase; ownership is enforced per-query. Live trading is NOT
exposed here and remains gated off until explicitly approved.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import (
    routes_alerts,
    routes_backtests,
    routes_market,
    routes_positions,
    routes_signals,
    routes_strategies,
    routes_trade_plan,
)
from .core.db import connect, env

app = FastAPI(
    title="Algomer API",
    version="0.1.0",
    description="Crypto trading intelligence — market data, signals, backtesting.",
)

# CORS: allow the Next.js dev origin (override via ALLOWED_ORIGINS, comma-sep).
_origins = (env("ALLOWED_ORIGINS") or "http://localhost:8888,http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_market.router)
app.include_router(routes_signals.router)
app.include_router(routes_backtests.router)
app.include_router(routes_alerts.router)
app.include_router(routes_strategies.router)
app.include_router(routes_trade_plan.router)
app.include_router(routes_positions.router)


@app.get("/healthz", tags=["health"])
def healthz():
    """Liveness — process is up."""
    return {"status": "ok"}


@app.get("/readyz", tags=["health"])
def readyz():
    """Readiness — database reachable."""
    try:
        with connect() as conn:
            conn.execute("select 1")
        return {"status": "ready", "db": "ok"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "degraded", "db": str(exc)[:120]}
