"""Candidate rule-based strategies from PRD §6 (Signal Engine).

Each strategy is a pure function of the OHLCV frame that returns a **target
position** Series aligned to the input index:

    1.0 = fully long (spot), 0.0 = flat

Spot-only / long-flat per the FRD §17 MVP assumption (no shorting, no leverage).

Crucially, the target at candle *t* is computed using only data up to and
including candle *t*'s close. The backtest engine (backtest.py) shifts these
targets forward one bar before filling, so there is no lookahead (FR-BT-005).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import indicators as ind

# A strategy is: (df, **params) -> target-position Series in {0.0, 1.0}.


def buy_and_hold(df: pd.DataFrame) -> pd.Series:
    """Baseline: always long. Everything else must beat this, net of costs."""
    return pd.Series(1.0, index=df.index)


def ema_crossover(df: pd.DataFrame, fast: int = 20, slow: int = 50) -> pd.Series:
    f = ind.ema(df["close"], fast)
    s = ind.ema(df["close"], slow)
    pos = (f > s).astype(float)
    pos[: slow] = 0.0  # warm-up: no position until indicators are valid
    return pos


def macd_crossover(
    df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.Series:
    m = ind.macd(df["close"], fast, slow, signal)
    pos = (m["macd"] > m["signal"]).astype(float)
    pos[: slow + signal] = 0.0
    return pos


def _stateful_from_entries_exits(
    index: pd.Index, enter: pd.Series, exit_: pd.Series
) -> pd.Series:
    """Carry a long/flat position forward given boolean enter/exit signals.

    Enter takes effect when `enter` is True and we're flat; exit when `exit_`
    is True and we're long. Resolved with a forward-fill of explicit state
    changes (vectorised, no per-row Python loop needed).
    """
    state = pd.Series(np.nan, index=index)
    state[enter & ~exit_] = 1.0
    state[exit_ & ~enter] = 0.0
    state = state.ffill().fillna(0.0)
    return state


def rsi_reversion(
    df: pd.DataFrame, period: int = 14, oversold: float = 30.0, overbought: float = 70.0
) -> pd.Series:
    """Go long when RSI is oversold; exit when overbought. Mean-reversion."""
    r = ind.rsi(df["close"], period)
    enter = r < oversold
    exit_ = r > overbought
    pos = _stateful_from_entries_exits(df.index, enter, exit_)
    pos[: period] = 0.0
    return pos


def donchian(df: pd.DataFrame, entry: int = 20, exit: int = 10) -> pd.Series:
    """Donchian channel breakout (pure price action, Turtle-style).

    Go long when the close breaks ABOVE the highest high of the prior `entry`
    bars; exit when it breaks BELOW the lowest low of the prior `exit` bars.
    The `.shift(1)` compares today's close to *previous* bars' extremes — no
    lookahead. The 0/1 state also doubles as a bull/bear regime for long/short.
    """
    upper = df["high"].rolling(entry).max().shift(1)
    lower = df["low"].rolling(exit).min().shift(1)
    enter_sig = df["close"] > upper
    exit_sig = df["close"] < lower
    pos = _stateful_from_entries_exits(df.index, enter_sig, exit_sig)
    pos[: entry] = 0.0
    return pos


# Registry consumed by the runner. Params chosen as common textbook defaults;
# the point of the study is to test these *as advertised*, not to curve-fit.
STRATEGIES: dict[str, callable] = {
    "Buy & Hold": buy_and_hold,
    "EMA Crossover (20/50)": lambda df: ema_crossover(df, 20, 50),
    "EMA Crossover (9/21)": lambda df: ema_crossover(df, 9, 21),
    "MACD Crossover (12/26/9)": lambda df: macd_crossover(df, 12, 26, 9),
    "RSI Reversion (14, 30/70)": lambda df: rsi_reversion(df, 14, 30, 70),
    "Donchian Breakout (20/10)": lambda df: donchian(df, 20, 10),
}
