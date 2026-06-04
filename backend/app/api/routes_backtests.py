"""Backtest endpoints (FRD §8). Ownership is enforced in SQL on every query."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, HTTPException

from ..services.backtest import BacktestConfig, optimize, run_and_persist
from .deps import CurrentUser, DbConn
from .schemas import BacktestDetail, BacktestRequest, BacktestSummary, OptimizeOut, TradeOut

router = APIRouter(prefix="/api/v1/backtests", tags=["backtests"])


@router.post("", response_model=BacktestDetail, status_code=201)
def create_backtest(
    req: BacktestRequest, user: dict = CurrentUser, conn: psycopg.Connection = DbConn
):
    """Run a backtest synchronously and persist it.

    MVP runs inline; production would enqueue to a worker (TDD §10).
    """
    cfg = BacktestConfig(
        symbol=req.symbol, timeframe=req.timeframe, rule=req.rule,
        params=req.params, start_capital=req.start_capital,
        fee_bps=req.fee_bps, slippage_bps=req.slippage_bps,
        lookback_days=req.lookback_days, sl_pct=req.sl_pct, tp_pct=req.tp_pct,
        direction=req.direction, leverage=req.leverage,
    )
    try:
        run_id, _ = run_and_persist(conn, user["id"], cfg)
    except ValueError as exc:  # unknown symbol / no data / bad rule
        raise HTTPException(422, str(exc))
    return _get_detail(conn, user["id"], run_id)


@router.post("/optimize", response_model=OptimizeOut)
def optimize_backtest(req: BacktestRequest, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    """Sweep the rule's parameters over the same window and rank them."""
    cfg = BacktestConfig(
        symbol=req.symbol, timeframe=req.timeframe, rule=req.rule, params=req.params,
        start_capital=req.start_capital, fee_bps=req.fee_bps, slippage_bps=req.slippage_bps,
        lookback_days=req.lookback_days, sl_pct=req.sl_pct, tp_pct=req.tp_pct,
        direction=req.direction, leverage=req.leverage,
    )
    try:
        return optimize(conn, cfg)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("", response_model=list[BacktestSummary])
def list_backtests(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    rows = conn.execute(
        """
        select id, config_snapshot->>'symbol', config_snapshot->>'rule',
               status, metrics, created_at
        from backtest_runs
        where user_id = %s
        order by created_at desc
        limit 100
        """,
        (user["id"],),
    ).fetchall()
    return [
        BacktestSummary(
            id=str(r[0]), symbol=r[1], rule=r[2], status=r[3],
            metrics=r[4], created_at=r[5].isoformat(),
        )
        for r in rows
    ]


@router.get("/{run_id}", response_model=BacktestDetail)
def get_backtest(run_id: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    return _get_detail(conn, user["id"], run_id)


@router.delete("/{run_id}", status_code=204)
def delete_backtest(run_id: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute(
        "delete from trades where source_id=%s and user_id=%s and account_kind='backtest'",
        (run_id, user["id"]),
    )
    conn.execute("delete from backtest_runs where id=%s and user_id=%s", (run_id, user["id"]))
    conn.commit()


@router.get("/{run_id}/trades", response_model=list[TradeOut])
def get_trades(run_id: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    # ownership: the run must belong to the caller
    owner = conn.execute(
        "select 1 from backtest_runs where id = %s and user_id = %s",
        (run_id, user["id"]),
    ).fetchone()
    if not owner:
        raise HTTPException(404, "Backtest not found")
    rows = conn.execute(
        """
        select side, entry_time, entry_price, exit_time, exit_price,
               qty, fees, pnl, exit_reason
        from trades
        where source_id = %s and user_id = %s
        order by entry_time desc
        """,
        (run_id, user["id"]),
    ).fetchall()
    return [
        TradeOut(
            side=r[0], entry_time=r[1].isoformat(), entry_price=float(r[2]),
            exit_time=r[3].isoformat() if r[3] else None,
            exit_price=float(r[4]) if r[4] is not None else None,
            qty=float(r[5]), fees=float(r[6]),
            pnl=float(r[7]) if r[7] is not None else None, exit_reason=r[8],
        )
        for r in rows
    ]


def _get_detail(conn: psycopg.Connection, user_id: str, run_id: str) -> BacktestDetail:
    row = conn.execute(
        """
        select id, config_snapshot, status, metrics, equity_curve, created_at
        from backtest_runs
        where id = %s and user_id = %s
        """,
        (run_id, user_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Backtest not found")
    cfg = row[1] or {}
    return BacktestDetail(
        id=str(row[0]), symbol=cfg.get("symbol"), rule=cfg.get("rule"),
        status=row[2], metrics=row[3], config=cfg,
        equity_curve=row[4] or [], created_at=row[5].isoformat(),
    )
