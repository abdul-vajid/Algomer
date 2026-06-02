"""Market-data read endpoints (FR-MKT-006). Read-only for any signed-in user."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, HTTPException, Query

from .deps import CurrentUser, DbConn
from .schemas import CandleOut, SymbolOut

router = APIRouter(prefix="/api/v1/market", tags=["market"])


@router.get("/symbols", response_model=list[SymbolOut])
def list_symbols(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    rows = conn.execute(
        "select canonical, base, quote, active from symbols order by canonical"
    ).fetchall()
    return [SymbolOut(canonical=r[0], base=r[1], quote=r[2], active=r[3]) for r in rows]


@router.get("/ohlcv", response_model=list[CandleOut])
def get_ohlcv(
    symbol: str = Query(..., examples=["BTC/USDT"]),
    timeframe: str = "1d",
    limit: int = Query(500, ge=1, le=5000),
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    sid = conn.execute(
        "select id from symbols where canonical = %s", (symbol,)
    ).fetchone()
    if not sid:
        raise HTTPException(404, f"Unknown symbol: {symbol}")
    rows = conn.execute(
        """
        select open_time, open, high, low, close, volume
        from ohlcv where symbol_id = %s and timeframe = %s
        order by open_time desc
        limit %s
        """,
        (sid[0], timeframe, limit),
    ).fetchall()
    # return ascending for charting convenience
    rows = list(reversed(rows))
    return [
        CandleOut(
            open_time=r[0].isoformat(), open=float(r[1]), high=float(r[2]),
            low=float(r[3]), close=float(r[4]), volume=float(r[5]),
        )
        for r in rows
    ]
