"""Alert engine — the server-side watcher that powers notifications.

Evaluates user-defined alert rules across symbols/timeframes and records a
notification when a condition newly triggers (transition-based, so it fires
once per event rather than every scan). Three condition kinds:

  signal  {rule, side}            — a rule's stance flips to BUY/SELL (per candle)
  rsi     {period, op, value}     — RSI crosses a threshold (per candle)
  price   {op, value}             — live price crosses a level (per tick)

Candle conditions dedup on the candle_close they fired for; price conditions
track last state ('0'/'1') and fire on the false→true transition.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from research.edge_study import indicators as ind
from . import signals as sig
from .market_data import fetch_tickers, load_candles_window

RULE_LABELS = {
    "ema_crossover": "EMA Crossover",
    "macd_crossover": "MACD Crossover",
    "rsi": "RSI",
    "volume_breakout": "Volume Breakout",
}


@dataclass
class EvalResult:
    fired: bool
    new_ref: str | None  # value to persist in alerts.last_ref (None = leave as-is)
    message: str | None = None


def _df_from_rows(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["open_time", "open", "high", "low", "close", "volume"])
    if not df.empty:
        df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
    return df


def eval_signal(df: pd.DataFrame, cfg: dict, canonical: str, tf: str, last_ref: str | None) -> EvalResult:
    rule, side = cfg["rule"], cfg["side"]
    res = sig.compute(df, rule)
    if len(res) < 2:
        return EvalResult(False, None)
    last, prev = res.iloc[-1], res.iloc[-2]
    ref = pd.Timestamp(last["candle_close"]).isoformat()
    flipped = last["signal"] == side and prev["signal"] != side
    if flipped and last_ref != ref:
        msg = f"{canonical}: {RULE_LABELS.get(rule, rule)} flipped to {side} on {tf} (confidence {int(last['confidence'])})"
        return EvalResult(True, ref, msg)
    return EvalResult(False, None)


def eval_rsi(df: pd.DataFrame, cfg: dict, canonical: str, tf: str, last_ref: str | None) -> EvalResult:
    period, op, value = int(cfg.get("period", 14)), cfg["op"], float(cfg["value"])
    r = ind.rsi(df["close"], period)
    if len(r) < 2:
        return EvalResult(False, None)
    last, prev = float(r.iloc[-1]), float(r.iloc[-2])
    ref = pd.Timestamp(df["open_time"].iloc[-1]).isoformat()
    crossed = (last < value and not (prev < value)) if op == "below" else (last > value and not (prev > value))
    if crossed and last_ref != ref:
        msg = f"{canonical}: RSI {period} crossed {op} {value:g} on {tf} (now {last:.1f})"
        return EvalResult(True, ref, msg)
    return EvalResult(False, None)


def eval_price(price: float, cfg: dict, canonical: str, last_ref: str | None) -> EvalResult:
    op, value = cfg["op"], float(cfg["value"])
    cond = price > value if op == "above" else price < value
    new_ref = "1" if cond else "0"
    if cond and last_ref != "1":
        msg = f"{canonical}: price crossed {op} {value:g} (now ${price:,.4f})"
        return EvalResult(True, new_ref, msg)
    return EvalResult(False, new_ref)  # persist state even when not firing


def scan_all(conn: psycopg.Connection) -> list[str]:
    """Evaluate every enabled alert; record events for new triggers. Returns
    the list of fired messages."""
    alerts = conn.execute(
        """
        select a.id, a.user_id, a.symbol_id, a.timeframe, a.kind, a.config,
               a.last_ref, s.canonical, s.exchange_sym
        from alerts a join symbols s on s.id = a.symbol_id
        where a.enabled
        """
    ).fetchall()
    if not alerts:
        return []

    # batch live prices for any price alerts
    price_syms = {a[8] for a in alerts if a[4] == "price"}
    tickers = fetch_tickers(list(price_syms)) if price_syms else {}

    candle_cache: dict[tuple, pd.DataFrame] = {}
    fired: list[str] = []

    for (aid, uid, sid, tf, kind, cfg, last_ref, canonical, ex_sym) in alerts:
        try:
            if kind in ("signal", "rsi"):
                key = (canonical, tf)
                if key not in candle_cache:
                    candle_cache[key] = _df_from_rows(load_candles_window(conn, canonical, tf, 200))
                df = candle_cache[key]
                if df.empty:
                    continue
                res = eval_signal(df, cfg, canonical, tf, last_ref) if kind == "signal" \
                    else eval_rsi(df, cfg, canonical, tf, last_ref)
            else:  # price
                t = tickers.get(ex_sym)
                if not t:
                    continue
                res = eval_price(t["price"], cfg, canonical, last_ref)
        except Exception:
            continue

        if res.fired:
            conn.execute(
                "insert into alert_events (alert_id, user_id, symbol_id, message) values (%s,%s,%s,%s)",
                (aid, uid, sid, res.message),
            )
            conn.execute(
                "update alerts set last_ref=%s, last_fired_at=now() where id=%s",
                (res.new_ref, aid),
            )
            fired.append(res.message or "")
        elif res.new_ref is not None and res.new_ref != last_ref:
            conn.execute("update alerts set last_ref=%s where id=%s", (res.new_ref, aid))

    conn.commit()
    return fired
