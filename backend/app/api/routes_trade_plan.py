"""Trade Plan endpoint — beginner-friendly buy/target/stop + mood + coaching."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, HTTPException, Query

from ..services.trade_plan import build_trade_plan
from .deps import CurrentUser, DbConn
from .schemas import TradePlanOut

router = APIRouter(prefix="/api/v1", tags=["trade-plan"])


@router.get("/trade-plan", response_model=TradePlanOut)
def trade_plan(
    symbol: str = Query(..., examples=["BTC/USDT"]),
    timeframe: str = "1h",
    capital: float = Query(10_000.0, gt=0),
    risk_pct: float = Query(1.0, gt=0, le=100),
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    try:
        return build_trade_plan(conn, symbol, timeframe, capital, risk_pct)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
