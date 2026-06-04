"""Continuous paper-trading engine.

Steps each active paper account forward on its strategy's latest closed candle:
opens/closes a long/flat position on the rule's signal (and honours stop-loss /
take-profit), applies fees + slippage, and updates cash + equity. This is the
forward, incremental sibling of the backtest engine — it proves a strategy on
live data with virtual money before any real capital is risked.

Long/flat, single position per account (matches the backtest model). Virtual
money only — never touches an exchange.
"""

from __future__ import annotations

import pandas as pd
import psycopg

from research.edge_study import strategies as st

# rule -> target-position series (same resolver the backtester uses)
RULES = {
    "buy_and_hold": lambda df, p: st.buy_and_hold(df),
    "ema_crossover": lambda df, p: st.ema_crossover(df, int(p.get("fast", 20)), int(p.get("slow", 50))),
    "macd_crossover": lambda df, p: st.macd_crossover(df, int(p.get("fast", 12)), int(p.get("slow", 26)), int(p.get("signal", 9))),
    "rsi_reversion": lambda df, p: st.rsi_reversion(df, int(p.get("period", 14)), float(p.get("oversold", 30)), float(p.get("overbought", 70))),
    "donchian": lambda df, p: st.donchian(df, int(p.get("entry", 20)), int(p.get("exit", 10))),
}


def _df(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["open_time", "open", "high", "low", "close", "volume"])
    if not df.empty:
        df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
    return df


def _open_trade(conn, account_id):
    return conn.execute(
        "select id, qty, entry_price, fees from trades "
        "where source_id=%s and account_kind='paper' and exit_time is null "
        "order by entry_time desc limit 1",
        (account_id,),
    ).fetchone()


def step_account(conn: psycopg.Connection, account: dict) -> list[str]:
    """Advance one paper account by (at most) its latest closed candle.
    Returns human-readable actions taken."""
    from .market_data import load_candles_window

    cfg = account["config"]
    symbol = cfg["symbol"]
    timeframe = cfg.get("timeframe", "1d")
    rule = cfg.get("rule", "ema_crossover")
    params = cfg.get("params", {})
    fee_rate = (float(cfg.get("fee_bps", 10)) + float(cfg.get("slippage_bps", 5))) / 10_000.0
    allocation = float(cfg.get("allocation", 1.0))
    sl_pct = float(cfg.get("sl_pct", 0) or 0)
    tp_pct = float(cfg.get("tp_pct", 0) or 0)

    sid_row = conn.execute("select id from symbols where canonical=%s", (symbol,)).fetchone()
    if not sid_row:
        return []
    sid = sid_row[0]

    rows = load_candles_window(conn, symbol, timeframe, 300)
    df = _df(rows)
    if len(df) < 3 or rule not in RULES:
        return []

    last = df.iloc[-1]
    candle_close = pd.Timestamp(last["open_time"]).isoformat()
    if account["last_processed"] and pd.Timestamp(account["last_processed"]).isoformat() == candle_close:
        return []  # already processed this candle

    target = RULES[rule](df, params)
    want_long = bool(target.iloc[-1] >= 1)
    price = float(last["close"])
    high, low = float(last["high"]), float(last["low"])

    acct_id = account["id"]
    uid = account["user_id"]
    strat_id = account["strategy_id"]
    cash = float(account["cash"])
    actions: list[str] = []

    pos = _open_trade(conn, acct_id)

    def close(exit_price: float, reason: str):
        nonlocal cash, pos
        tid, qty, entry_price, fees = pos[0], float(pos[1]), float(pos[2]), float(pos[3])
        exit_fee = qty * exit_price * fee_rate
        cash += qty * exit_price - exit_fee
        pnl = qty * (exit_price - entry_price) - (fees + exit_fee)
        conn.execute(
            "update trades set exit_time=%s, exit_price=%s, fees=%s, pnl=%s, exit_reason=%s where id=%s",
            (last["open_time"], exit_price, fees + exit_fee, pnl, reason, tid),
        )
        actions.append(f"{symbol} SELL {qty:.6g} @ {exit_price:.4g} ({reason}) pnl {pnl:+.2f}")
        pos = None

    # 1) risk exits on the open position (intrabar)
    if pos:
        entry_price = float(pos[2])
        if sl_pct and low <= entry_price * (1 - sl_pct / 100):
            close(entry_price * (1 - sl_pct / 100), "stop_loss")
        elif tp_pct and high >= entry_price * (1 + tp_pct / 100):
            close(entry_price * (1 + tp_pct / 100), "take_profit")

    # 2) signal-driven entries/exits
    if pos and not want_long:
        close(price, "signal")
    elif not pos and want_long:
        # size so that notional + fee fits the allocated budget
        budget = cash * allocation
        qty = budget / (price * (1 + fee_rate)) if price > 0 else 0.0
        entry_fee = qty * price * fee_rate
        if qty > 0 and qty * price + entry_fee <= cash + 1e-6:  # tolerant of fp rounding
            cash -= qty * price + entry_fee
            conn.execute(
                "insert into trades (account_kind, source_id, user_id, strategy_id, symbol_id, side, "
                "entry_time, entry_price, qty, fees) values ('paper',%s,%s,%s,%s,'buy',%s,%s,%s,%s)",
                (acct_id, uid, strat_id, sid, last["open_time"], price, qty, entry_fee),
            )
            actions.append(f"{symbol} BUY {qty:.6g} @ {price:.4g}")

    # 3) mark-to-market equity
    pos = _open_trade(conn, acct_id)
    equity = cash + (float(pos[1]) * price if pos else 0.0)
    conn.execute(
        "update paper_accounts set cash=%s, equity=%s, last_processed=%s, updated_at=now() where id=%s",
        (cash, equity, last["open_time"], acct_id),
    )
    conn.commit()
    return actions


def _active_accounts(conn) -> list[dict]:
    rows = conn.execute(
        """
        select pa.id, pa.user_id, pa.strategy_id, pa.cash,
               pa.last_processed, s.config
        from paper_accounts pa join strategies s on s.id = pa.strategy_id
        where pa.active
        """
    ).fetchall()
    return [
        {"id": r[0], "user_id": r[1], "strategy_id": r[2],
         "cash": r[3], "last_processed": r[4], "config": r[5]}
        for r in rows
    ]


def step_all(conn: psycopg.Connection) -> list[str]:
    out: list[str] = []
    for acct in _active_accounts(conn):
        try:
            out += step_account(conn, acct)
        except Exception:
            conn.rollback()
    return out
