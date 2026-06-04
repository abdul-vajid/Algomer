"""Signal engine (FRD §6 / PRD §6 F2).

Rule-based, deterministic signals over closed candles. Each rule maps an OHLCV
frame + params to a per-candle (signal, confidence) where signal ∈ {BUY, SELL,
HOLD} and confidence ∈ [0, 100].

Signals are STATE-based: they describe the rule's current stance on each closed
candle (a stance flip from one candle to the next is the actionable trigger).
Confidence is a documented, deterministic measure of conviction — never a
probability of profit.

No-lookahead (FR-SIG-005): only closed candles are stored in `ohlcv`, and every
indicator at bar t uses data through t only. The warm-up window is emitted as
HOLD/0 until indicators are valid.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import psycopg

from research.edge_study import indicators as ind


def _clamp(s: pd.Series) -> pd.Series:
    return s.clip(lower=0, upper=100).round().fillna(0).astype(int)


def _warmup(sig: pd.Series, conf: pd.Series, n: int) -> tuple[pd.Series, pd.Series]:
    sig = sig.copy()
    conf = conf.copy()
    sig.iloc[:n] = "HOLD"
    conf.iloc[:n] = 0
    return sig, conf


def ema_crossover(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    fast_n, slow_n = int(p.get("fast", 12)), int(p.get("slow", 26))
    fast, slow = ind.ema(df["close"], fast_n), ind.ema(df["close"], slow_n)
    spread = (fast - slow) / df["close"]
    sig = pd.Series(np.where(fast >= slow, "BUY", "SELL"), index=df.index)
    # 5% separation -> max conviction
    conf = _clamp(spread.abs() * 2000)
    return _warmup(sig, conf, slow_n)


def macd_crossover(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    fast_n, slow_n, sig_n = int(p.get("fast", 12)), int(p.get("slow", 26)), int(p.get("signal", 9))
    m = ind.macd(df["close"], fast_n, slow_n, sig_n)
    sig = pd.Series(np.where(m["macd"] >= m["signal"], "BUY", "SELL"), index=df.index)
    conf = _clamp((m["hist"].abs() / df["close"]) * 4000)
    return _warmup(sig, conf, slow_n + sig_n)


def rsi(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    period = int(p.get("period", 14))
    oversold, overbought = float(p.get("oversold", 30)), float(p.get("overbought", 70))
    r = ind.rsi(df["close"], period)
    sig = pd.Series("HOLD", index=df.index)
    sig[r < oversold] = "BUY"        # oversold -> expect mean reversion up
    sig[r > overbought] = "SELL"
    conf = pd.Series(0.0, index=df.index)
    conf[r < oversold] = (oversold - r[r < oversold]) / oversold * 100
    conf[r > overbought] = (r[r > overbought] - overbought) / (100 - overbought) * 100
    return _warmup(sig, _clamp(conf), period)


def donchian(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    """Price-action breakout: BUY when the close is above the prior `entry`-bar
    high, SELL when below the prior `exit`-bar low, else HOLD."""
    entry, exit_n = int(p.get("entry", 20)), int(p.get("exit", 10))
    upper = df["high"].rolling(entry).max().shift(1)
    lower = df["low"].rolling(exit_n).min().shift(1)
    sig = pd.Series("HOLD", index=df.index)
    sig[df["close"] > upper] = "BUY"
    sig[df["close"] < lower] = "SELL"
    conf = pd.Series(0.0, index=df.index)
    above = df["close"] > upper
    below = df["close"] < lower
    conf[above] = ((df["close"][above] / upper[above] - 1) * 2000)
    conf[below] = ((lower[below] / df["close"][below] - 1) * 2000)
    return _warmup(sig, _clamp(conf), entry)


def volume_breakout(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    window, mult = int(p.get("window", 20)), float(p.get("mult", 2.0))
    avg = df["volume"].rolling(window).mean()
    ratio = df["volume"] / avg
    bullish = df["close"] >= df["open"]
    breakout = ratio >= mult
    sig = pd.Series("HOLD", index=df.index)
    sig[breakout & bullish] = "BUY"
    sig[breakout & ~bullish] = "SELL"
    conf = pd.Series(0.0, index=df.index)
    conf[breakout] = (ratio[breakout] - 1.0) * 50.0
    return _warmup(sig, _clamp(conf), window)


RULES = {
    "ema_crossover": ema_crossover,
    "macd_crossover": macd_crossover,
    "rsi": rsi,
    "donchian": donchian,
    "volume_breakout": volume_breakout,
}

# Default params surfaced to the API / UI.
DEFAULT_PARAMS = {
    "ema_crossover": {"fast": 12, "slow": 26},
    "macd_crossover": {"fast": 12, "slow": 26, "signal": 9},
    "rsi": {"period": 14, "oversold": 30, "overbought": 70},
    "donchian": {"entry": 20, "exit": 10},
    "volume_breakout": {"window": 20, "mult": 2.0},
}


def compute(df: pd.DataFrame, rule: str, params: dict | None = None) -> pd.DataFrame:
    """Return a frame [candle_close, signal, confidence] for every candle."""
    if rule not in RULES:
        raise ValueError(f"Unknown rule '{rule}'. Known: {list(RULES)}")
    sig, conf = RULES[rule](df, params or DEFAULT_PARAMS[rule])
    return pd.DataFrame(
        {"candle_close": df["open_time"].values, "signal": sig.values, "confidence": conf.values}
    )


def generate_and_store(
    conn: psycopg.Connection, symbol_id: int, timeframe: str,
    rule: str, df: pd.DataFrame, params: dict | None = None, lookback: int = 180,
) -> int:
    """Compute signals and upsert the most recent `lookback` candles. Idempotent
    on (symbol_id, timeframe, rule, candle_close) per FR-SIG-006."""
    from psycopg.types.json import Jsonb

    params = params or DEFAULT_PARAMS[rule]
    out = compute(df, rule, params).tail(lookback)
    rows = [
        (symbol_id, timeframe, rule, Jsonb(params), r.signal, int(r.confidence), r.candle_close)
        for r in out.itertuples(index=False)
    ]
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into signals
                (symbol_id, timeframe, rule, params, signal, confidence, candle_close)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (symbol_id, timeframe, rule, candle_close) do update set
                signal = excluded.signal, confidence = excluded.confidence,
                params = excluded.params
            """,
            rows,
        )
    conn.commit()
    return len(rows)
