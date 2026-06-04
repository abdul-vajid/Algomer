"""Backtest service: Supabase OHLCV -> validated engine -> persisted results.

Reuses the engine validated in research/edge_study (single source of truth for
the return/equity math, incl. the no-lookahead guarantee) and adds:
  * loading candles from the Supabase `ohlcv` table,
  * a strategy resolver mapping a config to a target-position function,
  * a persistable trade ledger derived from the engine's equity segments,
  * writing a backtest_runs row + trades rows (FR-BT-002/006/009).

Trade-level price/qty are derived under the engine's long/flat, all-in model:
entry/exit prices are the close at the entry/exit bar, qty = equity/price, and
pnl comes straight from the equity curve — so the ledger always reconciles to
the authoritative metrics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from research.edge_study import indicators as ind
from research.edge_study import strategies as st
from research.edge_study.backtest import run_backtest
from research.edge_study.metrics import Metrics, compute_metrics

# Strategy resolver: rule name + params -> target-position Series.
RULES = {
    "buy_and_hold": lambda df, p: st.buy_and_hold(df),
    "ema_crossover": lambda df, p: st.ema_crossover(
        df, int(p.get("fast", 20)), int(p.get("slow", 50))
    ),
    "macd_crossover": lambda df, p: st.macd_crossover(
        df, int(p.get("fast", 12)), int(p.get("slow", 26)), int(p.get("signal", 9))
    ),
    "rsi_reversion": lambda df, p: st.rsi_reversion(
        df, int(p.get("period", 14)),
        float(p.get("oversold", 30)), float(p.get("overbought", 70)),
    ),
    "donchian": lambda df, p: st.donchian(df, int(p.get("entry", 20)), int(p.get("exit", 10))),
}


def directional_target(df: pd.DataFrame, rule: str, params: dict, direction: str) -> pd.Series:
    """Map a rule's long signal to a directional target in {-1, 0, +1}.

    long  : 0/+1 (the rule as-is)
    short : 0/-1 (short when the rule is bearish / overbought)
    both  : +1/-1 (always in the market, flipping with the trend)
    """
    base = RULES[rule](df, params or {})  # 0/1 long target
    if direction == "long" or rule == "buy_and_hold":
        return base
    if rule == "rsi_reversion":
        overbought = float((params or {}).get("overbought", 70))
        short_leg = (ind.rsi(df["close"], int((params or {}).get("period", 14))) > overbought).astype(float)
        return (-short_leg) if direction == "short" else (base - short_leg)
    # trend-style (ema/macd): base 1 = bullish, 0 = bearish
    return (base - 1.0) if direction == "short" else (base * 2 - 1.0)


_BARS_PER_DAY = {"1m": 1440, "5m": 288, "15m": 96, "1h": 24, "4h": 6, "1d": 1}
_MAX_BARS = 4000  # cap to keep backtests fast
# default windows pull as much history as is sensible -> more trades to judge
_DEFAULT_BARS = {"1d": 2500, "4h": 4000, "1h": 4000, "15m": 3000, "5m": 3000, "1m": 3000}


@dataclass
class BacktestConfig:
    symbol: str            # canonical, e.g. 'BTC/USDT'
    timeframe: str = "1d"
    rule: str = "ema_crossover"
    params: dict | None = None
    start_capital: float = 10_000.0
    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    lookback_days: int = 0   # 0 = default window for the timeframe
    sl_pct: float = 0.0      # stop-loss %, 0 = off
    tp_pct: float = 0.0      # take-profit %, 0 = off
    direction: str = "long"  # long | short | both
    leverage: float = 1.0

    def __post_init__(self):
        self.params = self.params or {}
        if self.rule not in RULES:
            raise ValueError(f"Unknown rule '{self.rule}'. Known: {list(RULES)}")
        if self.direction not in ("long", "short", "both"):
            raise ValueError("direction must be long, short or both")

    def uses_sltp(self) -> bool:
        return self.sl_pct > 0 or self.tp_pct > 0

    def uses_sim(self) -> bool:
        return self.direction != "long" or self.leverage > 1 or self.uses_sltp()

    def bars(self) -> int:
        if self.lookback_days and self.lookback_days > 0:
            return min(self.lookback_days * _BARS_PER_DAY.get(self.timeframe, 24), _MAX_BARS)
        return _DEFAULT_BARS.get(self.timeframe, 1500)

    def snapshot(self) -> dict:
        return {
            "symbol": self.symbol, "timeframe": self.timeframe,
            "rule": self.rule, "params": self.params,
            "start_capital": self.start_capital,
            "fee_bps": self.fee_bps, "slippage_bps": self.slippage_bps,
            "lookback_days": self.lookback_days,
            "sl_pct": self.sl_pct, "tp_pct": self.tp_pct,
            "direction": self.direction, "leverage": self.leverage,
        }


def load_ohlcv(conn: psycopg.Connection, symbol: str, timeframe: str) -> tuple[int, pd.DataFrame]:
    """Return (symbol_id, DataFrame) for the stored candles, ascending by time."""
    sid_row = conn.execute(
        "select id from symbols where canonical = %s", (symbol,)
    ).fetchone()
    if not sid_row:
        raise ValueError(f"Symbol not seeded: {symbol}")
    symbol_id = sid_row[0]

    rows = conn.execute(
        """
        select open_time, open, high, low, close, volume
        from ohlcv where symbol_id = %s and timeframe = %s
        order by open_time asc
        """,
        (symbol_id, timeframe),
    ).fetchall()
    if not rows:
        raise ValueError(f"No OHLCV for {symbol} {timeframe} — ingest it first.")

    df = pd.DataFrame(
        rows, columns=["open_time", "open", "high", "low", "close", "volume"]
    )
    df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = df[c].astype(float)
    return symbol_id, df


def load_window(conn: psycopg.Connection, symbol: str, timeframe: str, bars: int) -> tuple[int, pd.DataFrame]:
    """Load the most recent `bars` candles for a backtest window, fetching any
    missing history from Binance (so intraday timeframes work, not just 1d)."""
    from .market_data import load_candles_window

    sid = conn.execute("select id from symbols where canonical=%s", (symbol,)).fetchone()
    if not sid:
        raise ValueError(f"Symbol not seeded: {symbol}")
    rows = load_candles_window(conn, symbol, timeframe, bars)
    if not rows:
        raise ValueError(f"No OHLCV for {symbol} {timeframe}")
    df = pd.DataFrame(rows, columns=["open_time", "open", "high", "low", "close", "volume"])
    df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = df[c].astype(float)
    return sid[0], df


def _intraday_metrics(result, start_capital: float) -> dict:
    """Day-trading-relevant stats: turnover, hold time, expectancy, fee drag."""
    eq = result.equity
    elapsed_days = max(pd.Timedelta(eq.index[-1] - eq.index[0]).total_seconds() / 86_400.0, 1e-9)
    trades = result.trades
    pnls = [t.pnl for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    holds = [(pd.Timestamp(t.exit_time) - pd.Timestamp(t.entry_time)).total_seconds() / 3600.0
             for t in trades if t.exit_time is not None]
    total_fees = sum(t.fees for t in trades)
    mc = cur = 0
    for p in pnls:
        cur = cur + 1 if p < 0 else 0
        mc = max(mc, cur)
    n = len(trades)
    net_profit = float(eq.iloc[-1]) - start_capital
    gross_profit = net_profit + total_fees  # what you'd have made without fees
    # fee drag = fees as a share of the gross profit they ate into. For a
    # losing strategy where even pre-fee it lost, fall back to fees vs stake.
    if gross_profit > 0:
        fee_drag = total_fees / gross_profit * 100
    else:
        fee_drag = total_fees / start_capital * 100 if start_capital else 0.0
    return {
        "trades_per_day": round(n / elapsed_days, 2),
        "avg_hold_hours": round(sum(holds) / len(holds), 1) if holds else None,
        "expectancy": round(sum(pnls) / n, 2) if n else 0.0,
        "avg_win": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "max_consecutive_losses": mc,
        "total_fees": round(total_fees, 2),
        "fee_drag_pct": round(fee_drag, 2),
        "elapsed_days": round(elapsed_days, 1),
    }


def run_sim(df: pd.DataFrame, target: pd.Series, start_capital: float,
            fee_bps: float, slippage_bps: float, sl_pct: float, tp_pct: float,
            leverage: float = 1.0):
    """Bar-by-bar LONG/SHORT backtest with leverage, stop-loss/take-profit and
    isolated-margin liquidation.

    `target` ∈ {-1, 0, +1} (short / flat / long), decided at close[t-1] and
    filled at open[t] (no lookahead). All-in: each position commits the whole
    equity as margin; notional = equity × leverage. While in a position, an
    intrabar liquidation / stop / take-profit exits at the level (worst-first).
    A liquidation wipes the equity (the cost of all-in leverage).
    """
    import numpy as np
    from research.edge_study.backtest import BacktestResult, Trade

    o = df["open"].values; h = df["high"].values
    lo = df["low"].values; c = df["close"].values
    times = df["open_time"].reset_index(drop=True)
    tgt = target.reset_index(drop=True).fillna(0).clip(-1, 1).round().astype(int).values
    cost = (fee_bps + slippage_bps) / 10_000.0
    sl = sl_pct / 100.0 if sl_pct else None
    tp = tp_pct / 100.0 if tp_pct else None
    n = len(df)

    equity = start_capital
    in_pos = False
    direction = 0
    blocked = 0   # direction we just stop/take-exited — don't re-enter until signal resets
    entry = qty = margin = entry_fee = 0.0
    entry_time = None
    entry_equity = start_capital
    eq_curve = np.empty(n)
    pos_arr = np.zeros(n)
    trades: list = []

    def _close(px: float, i: int, reason: str):
        nonlocal equity, in_pos, direction, qty, blocked
        exit_fee = qty * px * cost
        realized = max(margin - entry_fee - exit_fee + direction * (px - entry) * qty, 0.0)
        t = Trade(entry_time, times.iloc[i], entry_equity, realized, entry, px,
                  qty, entry_fee + exit_fee, reason, "long" if direction > 0 else "short")
        trades.append(t)
        equity = realized
        if reason in ("stop_loss", "take_profit", "liquidation"):
            blocked = direction  # don't re-enter this direction until the signal resets
        in_pos = False
        direction = 0
        qty = 0.0

    for i in range(n):
        desired = tgt[i - 1] if i > 0 else 0
        if desired != blocked:
            blocked = 0  # signal left the blocked direction — re-entry allowed again
        if i > 0:
            if in_pos and desired != direction:
                _close(o[i], i, "signal")
            # enter only on a fresh signal — never immediately after a stop/take in
            # the same direction (prevents stop-out → re-enter churn)
            if not in_pos and desired != 0 and desired != blocked and equity > 1e-6:
                direction = desired
                entry = o[i]
                margin = equity
                qty = (margin * leverage) / entry
                entry_fee = qty * entry * cost
                entry_time = times.iloc[i]
                entry_equity = equity
                in_pos = True
        if in_pos:
            liq = entry * (1 - direction * (1.0 / leverage))  # long: e(1-1/L), short: e(1+1/L)
            stop_p = (entry * (1 - sl) if direction > 0 else entry * (1 + sl)) if sl else None
            tp_p = (entry * (1 + tp) if direction > 0 else entry * (1 - tp)) if tp else None
            exit_px = reason = None
            if direction > 0:
                if leverage > 1 and lo[i] <= liq:
                    exit_px, reason = liq, "liquidation"
                elif stop_p is not None and lo[i] <= stop_p:
                    exit_px, reason = stop_p, "stop_loss"
                elif tp_p is not None and h[i] >= tp_p:
                    exit_px, reason = tp_p, "take_profit"
            else:
                if leverage > 1 and h[i] >= liq:
                    exit_px, reason = liq, "liquidation"
                elif stop_p is not None and h[i] >= stop_p:
                    exit_px, reason = stop_p, "stop_loss"
                elif tp_p is not None and lo[i] <= tp_p:
                    exit_px, reason = tp_p, "take_profit"
            if exit_px is not None:
                _close(exit_px, i, reason)
        eq_curve[i] = max(margin - entry_fee + direction * (c[i] - entry) * qty, 0.0) if in_pos else equity
        pos_arr[i] = float(direction)

    if in_pos:  # final mark-to-market
        x = c[-1]
        exit_fee = qty * x * cost
        realized = max(margin - entry_fee - exit_fee + direction * (x - entry) * qty, 0.0)
        trades.append(Trade(entry_time, times.iloc[-1], entry_equity, realized, entry, x,
                            qty, entry_fee + exit_fee, "end", "long" if direction > 0 else "short"))
        equity = realized

    eq = pd.Series(eq_curve, index=df["open_time"].values)
    net_ret = eq.pct_change().fillna(0.0)
    pos = pd.Series(pos_arr, index=df["open_time"].values)
    return BacktestResult(equity=eq, net_ret=net_ret, position=pos, trades=trades,
                          start_capital=start_capital, fee_bps=fee_bps, slippage_bps=slippage_bps)


def _finite(x: float) -> float | None:
    return x if isinstance(x, (int, float)) and math.isfinite(x) else None


def _equity_curve(equity: pd.Series, max_points: int = 2000) -> list[dict]:
    step = max(1, len(equity) // max_points)
    pts = equity.iloc[::step]
    return [{"t": pd.Timestamp(t).isoformat(), "equity": float(v)}
            for t, v in pts.items()]


def _param_grid(rule: str) -> list[dict]:
    """A broad grid (100+ combos for the sweepable rules) for optimisation."""
    if rule in ("ema_crossover", "macd_crossover"):
        fasts = (3, 5, 8, 9, 10, 12, 15, 18, 20, 25, 30, 40, 50)
        slows = (20, 26, 30, 40, 50, 60, 75, 100, 150, 200, 250, 300)
        out = []
        for fast in fasts:
            for slow in slows:
                if fast < slow:
                    out.append({"fast": fast, "slow": slow} if rule == "ema_crossover"
                               else {"fast": fast, "slow": slow, "signal": 9})
        return out
    if rule == "rsi_reversion":
        return [{"period": p, "oversold": o, "overbought": 100 - o}
                for p in (5, 7, 9, 10, 12, 14, 16, 18, 21, 25, 30)
                for o in (10, 15, 20, 22, 25, 28, 30, 32, 35, 40)]
    if rule == "donchian":
        return [{"entry": e, "exit": x}
                for e in (10, 15, 20, 25, 30, 40, 50, 55, 70, 100)
                for x in (5, 10, 15, 20, 25, 30) if x <= e]
    return [{}]  # buy_and_hold has no parameters to sweep


def optimize(conn: psycopg.Connection, cfg: BacktestConfig) -> dict:
    """Sweep the rule's parameter grid over the same window and rank by Sharpe.
    Loads candles once. Returns ranked rows + an overfitting warning."""
    _, df = load_window(conn, cfg.symbol, cfg.timeframe, cfg.bars())
    use_sim = cfg.uses_sim()
    rows = []
    for params in _param_grid(cfg.rule):
        if use_sim:
            tgt = directional_target(df, cfg.rule, params, cfg.direction)
            res = run_sim(df, tgt, cfg.start_capital, cfg.fee_bps, cfg.slippage_bps,
                          cfg.sl_pct, cfg.tp_pct, cfg.leverage)
        else:
            res = run_backtest(df, RULES[cfg.rule](df, params), start_capital=cfg.start_capital,
                               fee_bps=cfg.fee_bps, slippage_bps=cfg.slippage_bps)
        m = compute_metrics(res, cfg.timeframe)
        rows.append({
            "params": params,
            "return_pct": _finite(m.total_return_pct),
            "sharpe": _finite(m.sharpe),
            "max_drawdown_pct": _finite(m.max_drawdown_pct),
            "win_rate_pct": _finite(m.win_rate_pct),
            "num_trades": m.num_trades,
        })
    rows.sort(key=lambda r: (r["sharpe"] if r["sharpe"] is not None else -99), reverse=True)
    return {
        "results": rows,
        "warning": ("Picking the parameters that worked best on past data is overfitting — "
                    "the top combo is unlikely to repeat live. Use it as a starting point, "
                    "prefer a broad plateau of decent results over a single spike, and "
                    "forward-test in paper before trusting it."),
        "range": [df["open_time"].iloc[0].isoformat(), df["open_time"].iloc[-1].isoformat()],
    }


def run_and_persist(
    conn: psycopg.Connection, user_id: str, cfg: BacktestConfig,
    strategy_id: str | None = None,
) -> tuple[str, Metrics]:
    """Run the backtest on stored candles and persist run + trades. Returns
    (backtest_run_id, metrics)."""
    symbol_id, df = load_window(conn, cfg.symbol, cfg.timeframe, cfg.bars())
    if cfg.uses_sim():
        target = directional_target(df, cfg.rule, cfg.params, cfg.direction)
        result = run_sim(df, target, cfg.start_capital, cfg.fee_bps,
                         cfg.slippage_bps, cfg.sl_pct, cfg.tp_pct, cfg.leverage)
    else:
        target = RULES[cfg.rule](df, cfg.params)
        result = run_backtest(
            df, target, start_capital=cfg.start_capital,
            fee_bps=cfg.fee_bps, slippage_bps=cfg.slippage_bps,
        )
    metrics = compute_metrics(result, cfg.timeframe)

    # Buy & Hold benchmark over the same data + window
    bh = run_backtest(df, st.buy_and_hold(df), start_capital=cfg.start_capital,
                      fee_bps=cfg.fee_bps, slippage_bps=cfg.slippage_bps)
    bh_metrics = compute_metrics(bh, cfg.timeframe)

    metrics_json = {
        "total_return_pct": _finite(metrics.total_return_pct),
        "net_profit": _finite(metrics.net_profit),
        "cagr_pct": _finite(metrics.cagr_pct),
        "sharpe": _finite(metrics.sharpe),
        "max_drawdown_pct": _finite(metrics.max_drawdown_pct),
        "win_rate_pct": _finite(metrics.win_rate_pct),
        "profit_factor": _finite(metrics.profit_factor),
        "num_trades": metrics.num_trades,
        "time_in_market_pct": _finite(metrics.time_in_market_pct),
        **_intraday_metrics(result, cfg.start_capital),
        "benchmark_return_pct": _finite(bh_metrics.total_return_pct),
        "beats_buy_hold": bool(metrics.total_return_pct > bh_metrics.total_return_pct),
        "benchmark_curve": _equity_curve(bh.equity, max_points=300),
    }

    # AI review of the result (best-effort; None if no key/unavailable)
    from . import ai
    review = ai.review_backtest({**cfg.snapshot(), **{k: v for k, v in metrics_json.items() if k != "benchmark_curve"}})
    if review:
        metrics_json["ai_review"] = review

    with conn.cursor() as cur:
        cur.execute(
            """
            insert into backtest_runs
                (user_id, strategy_id, strategy_version, config_snapshot,
                 range_start, range_end, start_capital, fee_bps, slippage_bps,
                 status, metrics, equity_curve, completed_at)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'done', %s, %s, now())
            returning id
            """,
            (
                user_id, strategy_id, None, Jsonb(cfg.snapshot()),
                df["open_time"].iloc[0], df["open_time"].iloc[-1],
                cfg.start_capital, cfg.fee_bps, cfg.slippage_bps,
                Jsonb(metrics_json), Jsonb(_equity_curve(result.equity)),
            ),
        )
        run_id = cur.fetchone()[0]

        trade_rows = []
        for t in result.trades:
            side = "sell" if getattr(t, "direction", "long") == "short" else "buy"
            trade_rows.append((
                "backtest", run_id, user_id, strategy_id, symbol_id, side,
                t.entry_time, t.entry_price, t.exit_time, t.exit_price, t.qty,
                t.fees, t.pnl, getattr(t, "exit_reason", "signal"),
            ))
        if trade_rows:
            cur.executemany(
                """
                insert into trades
                    (account_kind, source_id, user_id, strategy_id, symbol_id,
                     side, entry_time, entry_price, exit_time, exit_price, qty,
                     fees, pnl, exit_reason)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                trade_rows,
            )
    conn.commit()
    return str(run_id), metrics
