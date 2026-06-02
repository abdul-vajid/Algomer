"""Leveraged paper positions taken from a Trade Plan (virtual money).

Long/short with leverage, isolated-margin accounting: P&L = direction ×
(exit − entry) × qty, and the loss is capped at the margin (liquidation).
Entry/exit fill at the live Binance price (a market order). No exchange,
no real funds.
"""

from __future__ import annotations

import psycopg
from psycopg.types.json import Jsonb

from .market_data import fetch_ticker, fetch_tickers


def _resolve(conn, symbol):
    row = conn.execute("select id, exchange_sym from symbols where canonical=%s", (symbol,)).fetchone()
    if not row:
        raise ValueError(f"Unknown symbol: {symbol}")
    return row[0], row[1]


def open_position(conn: psycopg.Connection, user_id: str, symbol: str, direction: str,
                  margin: float, leverage: float, stop=None, target=None, plan=None) -> str:
    if direction not in ("long", "short"):
        raise ValueError("direction must be long or short")
    if margin <= 0 or leverage <= 0:
        raise ValueError("margin and leverage must be positive")
    sid, ex = _resolve(conn, symbol)
    entry = fetch_ticker(ex)["price"]
    notional = margin * leverage
    qty = notional / entry
    liq = entry * (1 - 1 / leverage) if direction == "long" else entry * (1 + 1 / leverage)
    row = conn.execute(
        """
        insert into positions (user_id, symbol_id, direction, leverage, entry_price, qty,
                               margin, notional, stop, target, liquidation, plan)
        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id
        """,
        (user_id, sid, direction, leverage, entry, qty, margin, notional, stop, target,
         round(liq, 8), Jsonb(plan) if plan is not None else None),
    ).fetchone()
    conn.commit()
    return str(row[0])


def _pnl(direction: str, entry: float, price: float, qty: float, margin: float) -> float:
    raw = (price - entry) * qty if direction == "long" else (entry - price) * qty
    return max(raw, -margin)  # isolated margin: can't lose more than you put up


def close_position(conn: psycopg.Connection, user_id: str, pid: str) -> None:
    row = conn.execute(
        "select s.exchange_sym, p.direction, p.entry_price, p.qty, p.margin, p.status "
        "from positions p join symbols s on s.id=p.symbol_id where p.id=%s and p.user_id=%s",
        (pid, user_id),
    ).fetchone()
    if not row:
        raise ValueError("Position not found")
    if row[5] == "closed":
        return
    ex, direction, entry, qty, margin = row[0], row[1], float(row[2]), float(row[3]), float(row[4])
    price = fetch_ticker(ex)["price"]
    pnl = _pnl(direction, entry, price, qty, margin)
    conn.execute(
        "update positions set status='closed', exit_price=%s, pnl=%s, return_pct=%s, closed_at=now() where id=%s",
        (price, round(pnl, 6), round(pnl / margin * 100, 4), pid),
    )
    conn.commit()


def list_positions(conn: psycopg.Connection, user_id: str) -> list[dict]:
    rows = conn.execute(
        """
        select p.id, s.canonical, s.exchange_sym, p.direction, p.leverage, p.entry_price,
               p.qty, p.margin, p.notional, p.stop, p.target, p.liquidation, p.status,
               p.exit_price, p.pnl, p.return_pct, p.opened_at, p.closed_at
        from positions p join symbols s on s.id = p.symbol_id
        where p.user_id=%s order by p.opened_at desc limit 200
        """,
        (user_id,),
    ).fetchall()
    open_syms = {r[2] for r in rows if r[12] == "open"}
    ticks = fetch_tickers(list(open_syms)) if open_syms else {}

    out = []
    for r in rows:
        (pid, canon, ex, direction, lev, entry, qty, margin, notional, stop, target,
         liq, status, exit_price, pnl, ret, opened, closed) = r
        entry, qty, margin = float(entry), float(qty), float(margin)
        if status == "open":
            mark = ticks.get(ex, {}).get("price", entry)
            cur_pnl = _pnl(direction, entry, mark, qty, margin)
            cur_ret = cur_pnl / margin * 100
        else:
            mark = float(exit_price) if exit_price is not None else entry
            cur_pnl = float(pnl) if pnl is not None else 0.0
            cur_ret = float(ret) if ret is not None else 0.0
        out.append({
            "id": str(pid), "symbol": canon, "direction": direction, "leverage": float(lev),
            "entry_price": entry, "qty": qty, "margin": margin, "notional": float(notional),
            "stop": float(stop) if stop is not None else None,
            "target": float(target) if target is not None else None,
            "liquidation": float(liq) if liq is not None else None,
            "status": status, "mark_price": round(float(mark), 8),
            "pnl": round(cur_pnl, 4), "return_pct": round(cur_ret, 2),
            "opened_at": opened.isoformat(), "closed_at": closed.isoformat() if closed else None,
        })
    return out
