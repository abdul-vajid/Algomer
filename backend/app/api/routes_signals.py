"""Signal read endpoints (FRD §6). Signals are shared market data: read-only
for any signed-in user (writes happen in the worker via the secret-key path)."""

from __future__ import annotations

from typing import Optional

import psycopg
from fastapi import APIRouter, HTTPException, Query

from .deps import CurrentUser, DbConn
from .schemas import SignalOut

router = APIRouter(prefix="/api/v1/signals", tags=["signals"])


@router.get("/latest", response_model=list[SignalOut])
def latest_signals(
    symbol: str = Query(..., examples=["BTC/USDT"]),
    timeframe: str = "1d",
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    """The most recent signal per rule for a symbol — the current stance."""
    sid = conn.execute("select id from symbols where canonical = %s", (symbol,)).fetchone()
    if not sid:
        raise HTTPException(404, f"Unknown symbol: {symbol}")
    rows = conn.execute(
        """
        select distinct on (rule)
               rule, signal, confidence, candle_close, params
        from signals
        where symbol_id = %s and timeframe = %s
        order by rule, candle_close desc
        """,
        (sid[0], timeframe),
    ).fetchall()
    return [
        SignalOut(
            symbol=symbol, timeframe=timeframe, rule=r[0], signal=r[1],
            confidence=r[2], candle_close=r[3].isoformat(), params=r[4],
        )
        for r in rows
    ]


@router.get("", response_model=list[SignalOut])
def signal_history(
    symbol: str = Query(..., examples=["BTC/USDT"]),
    timeframe: str = "1d",
    rule: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    user: dict = CurrentUser,
    conn: psycopg.Connection = DbConn,
):
    sid = conn.execute("select id from symbols where canonical = %s", (symbol,)).fetchone()
    if not sid:
        raise HTTPException(404, f"Unknown symbol: {symbol}")
    clause = "and rule = %s" if rule else ""
    args: tuple = (sid[0], timeframe) + ((rule,) if rule else ()) + (limit,)
    rows = conn.execute(
        f"""
        select rule, signal, confidence, candle_close, params
        from signals
        where symbol_id = %s and timeframe = %s {clause}
        order by candle_close desc
        limit %s
        """,
        args,
    ).fetchall()
    return [
        SignalOut(
            symbol=symbol, timeframe=timeframe, rule=r[0], signal=r[1],
            confidence=r[2], candle_close=r[3].isoformat(), params=r[4],
        )
        for r in rows
    ]
