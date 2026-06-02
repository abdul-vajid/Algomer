"""Strategies CRUD + continuous paper trading. Owner-scoped throughout."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from ..services.market_data import load_candles_window
from ..services.paper import step_account
from .deps import CurrentUser, DbConn
from .schemas import (
    PaperPosition,
    PaperStatus,
    PaperSummary,
    StrategyCreate,
    StrategyOut,
    TradeOut,
)

router = APIRouter(prefix="/api/v1/strategies", tags=["strategies"])


def _config(req: StrategyCreate) -> dict:
    return {
        "symbol": req.symbol, "timeframe": req.timeframe, "rule": req.rule,
        "params": req.params, "allocation": req.allocation,
        "sl_pct": req.sl_pct, "tp_pct": req.tp_pct,
        "fee_bps": req.fee_bps, "slippage_bps": req.slippage_bps,
    }


@router.post("", response_model=StrategyOut, status_code=201)
def create_strategy(req: StrategyCreate, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    if not conn.execute("select 1 from symbols where canonical=%s", (req.symbol,)).fetchone():
        raise HTTPException(404, f"Unknown symbol: {req.symbol}")
    row = conn.execute(
        "insert into strategies (user_id, name, config) values (%s,%s,%s) returning id",
        (user["id"], req.name, Jsonb(_config(req))),
    ).fetchone()
    conn.commit()
    return _strategy_detail(conn, user["id"], str(row[0]))


@router.get("", response_model=list[StrategyOut])
def list_strategies(user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    rows = conn.execute(
        """
        select st.id, st.name, st.status, st.mode, st.enabled, st.config, st.created_at,
               pa.active, pa.initial_capital, pa.equity
        from strategies st
        left join paper_accounts pa on pa.strategy_id = st.id
        where st.user_id = %s order by st.created_at desc
        """,
        (user["id"],),
    ).fetchall()
    out = []
    for r in rows:
        paper = None
        if r[7] is not None:  # has a paper account
            init = float(r[8] or 0) or 1.0
            equity = float(r[9] or 0)
            paper = PaperSummary(active=r[7], initial_capital=float(r[8] or 0),
                                 equity=equity, return_pct=(equity / init - 1) * 100)
        out.append(StrategyOut(
            id=str(r[0]), name=r[1], status=r[2], mode=r[3], enabled=r[4],
            config=r[5], created_at=r[6].isoformat(), paper=paper,
        ))
    return out


@router.get("/{sid}", response_model=StrategyOut)
def get_strategy(sid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    return _strategy_detail(conn, user["id"], sid)


@router.delete("/{sid}", status_code=204)
def delete_strategy(sid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute("delete from strategies where id=%s and user_id=%s", (sid, user["id"]))
    conn.commit()


# ---- paper trading --------------------------------------------------------
class _StartBody(BaseModel):
    initial_capital: float = 10_000.0


@router.post("/{sid}/paper/start", response_model=PaperStatus)
def paper_start(sid: str, body: _StartBody, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    strat = conn.execute(
        "select config from strategies where id=%s and user_id=%s", (sid, user["id"])
    ).fetchone()
    if not strat:
        raise HTTPException(404, "Strategy not found")
    cap = float(body.initial_capital)
    # fresh run: reset/insert the paper account, clear prior paper trades
    acct = conn.execute("select id from paper_accounts where strategy_id=%s and user_id=%s", (sid, user["id"])).fetchone()
    if acct:
        conn.execute("delete from trades where source_id=%s and account_kind='paper'", (acct[0],))
        conn.execute(
            "update paper_accounts set cash=%s, equity=%s, initial_capital=%s, active=true, "
            "last_processed=null, updated_at=now() where id=%s",
            (cap, cap, cap, acct[0]),
        )
    else:
        conn.execute(
            "insert into paper_accounts (user_id, strategy_id, cash, equity, initial_capital, active) "
            "values (%s,%s,%s,%s,%s,true)",
            (user["id"], sid, cap, cap, cap),
        )
    conn.execute("update strategies set mode='paper', status='paper', enabled=true where id=%s", (sid,))
    conn.commit()
    return _paper_status(conn, user["id"], sid)


@router.post("/{sid}/paper/stop", response_model=PaperStatus)
def paper_stop(sid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    conn.execute(
        "update paper_accounts set active=false, updated_at=now() where strategy_id=%s and user_id=%s",
        (sid, user["id"]),
    )
    conn.execute("update strategies set enabled=false where id=%s and user_id=%s", (sid, user["id"]))
    conn.commit()
    return _paper_status(conn, user["id"], sid)


@router.post("/{sid}/paper/step", response_model=PaperStatus)
def paper_step(sid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    """Manually advance one step (useful to demo without waiting for the cron)."""
    acct = conn.execute(
        """
        select pa.id, pa.user_id, pa.strategy_id, pa.cash, pa.last_processed, s.config
        from paper_accounts pa join strategies s on s.id = pa.strategy_id
        where pa.strategy_id=%s and pa.user_id=%s
        """,
        (sid, user["id"]),
    ).fetchone()
    if not acct:
        raise HTTPException(404, "No paper account — start paper trading first")
    step_account(conn, {
        "id": acct[0], "user_id": acct[1], "strategy_id": acct[2],
        "cash": acct[3], "last_processed": acct[4], "config": acct[5],
    })
    return _paper_status(conn, user["id"], sid)


@router.get("/{sid}/paper", response_model=PaperStatus)
def paper_status(sid: str, user: dict = CurrentUser, conn: psycopg.Connection = DbConn):
    return _paper_status(conn, user["id"], sid)


# ---- helpers --------------------------------------------------------------
def _strategy_detail(conn, user_id, sid) -> StrategyOut:
    r = conn.execute(
        """
        select st.id, st.name, st.status, st.mode, st.enabled, st.config, st.created_at,
               pa.active, pa.initial_capital, pa.equity
        from strategies st left join paper_accounts pa on pa.strategy_id = st.id
        where st.id=%s and st.user_id=%s
        """,
        (sid, user_id),
    ).fetchone()
    if not r:
        raise HTTPException(404, "Strategy not found")
    paper = None
    if r[7] is not None:
        init = float(r[8] or 0) or 1.0
        equity = float(r[9] or 0)
        paper = PaperSummary(active=r[7], initial_capital=float(r[8] or 0),
                             equity=equity, return_pct=(equity / init - 1) * 100)
    return StrategyOut(
        id=str(r[0]), name=r[1], status=r[2], mode=r[3], enabled=r[4],
        config=r[5], created_at=r[6].isoformat(), paper=paper,
    )


def _paper_status(conn, user_id, sid) -> PaperStatus:
    acct = conn.execute(
        "select id, cash, equity, initial_capital, active from paper_accounts "
        "where strategy_id=%s and user_id=%s",
        (sid, user_id),
    ).fetchone()
    if not acct:
        raise HTTPException(404, "No paper account for this strategy")
    acct_id, cash, equity, init, active = acct
    cash, equity, init = float(cash), float(equity), float(init or 0) or 1.0
    cfg = conn.execute("select config from strategies where id=%s", (sid,)).fetchone()[0]

    # open position (if any) marked to the latest price
    pos = None
    op = conn.execute(
        "select symbol_id, qty, entry_price from trades where source_id=%s and account_kind='paper' "
        "and exit_time is null order by entry_time desc limit 1",
        (acct_id,),
    ).fetchone()
    if op:
        rows = load_candles_window(conn, cfg["symbol"], cfg.get("timeframe", "1d"), 2)
        price = float(rows[-1][4]) if rows else float(op[2])
        qty, entry = float(op[1]), float(op[2])
        pos = PaperPosition(symbol=cfg["symbol"], qty=qty, entry_price=entry,
                            current_price=price, unrealized_pnl=qty * (price - entry))

    trades = conn.execute(
        "select side, entry_time, entry_price, exit_time, exit_price, qty, fees, pnl, exit_reason "
        "from trades where source_id=%s and account_kind='paper' order by entry_time desc limit 100",
        (acct_id,),
    ).fetchall()
    tlist = [
        TradeOut(side=t[0], entry_time=t[1].isoformat(), entry_price=float(t[2]),
                 exit_time=t[3].isoformat() if t[3] else None,
                 exit_price=float(t[4]) if t[4] is not None else None,
                 qty=float(t[5]), fees=float(t[6]),
                 pnl=float(t[7]) if t[7] is not None else None, exit_reason=t[8])
        for t in trades
    ]
    return PaperStatus(active=active, initial_capital=init, cash=cash, equity=equity,
                       return_pct=(equity / init - 1) * 100, position=pos, trades=tlist)
