"""Honest long/flat backtester (TDD §8.2).

Design goals, in order: (1) no lookahead, (2) realistic costs, (3) a per-trade
ledger and equity curve, (4) reproducibility.

Accounting model
----------------
- A strategy emits a *target position* decided at the close of bar ``t`` using
  only data through ``t`` (see strategies.py).
- We can only act on the next bar, so the position actually **held during bar
  t** is ``target.shift(1)``. This single shift is what guarantees
  no-lookahead (FR-BT-005).
- The return earned while holding during bar ``t`` is the close-to-close
  return ``close[t]/close[t-1] - 1``.
- Every change in exposure (enter or exit) pays ``fee + slippage`` on the
  traded notional. A round-trip therefore pays costs twice.

Long/flat, single instrument, spot — matching the FRD §17 MVP assumption.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Trade:
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_equity: float
    exit_equity: float

    @property
    def ret(self) -> float:
        return self.exit_equity / self.entry_equity - 1.0


@dataclass
class BacktestResult:
    equity: pd.Series
    net_ret: pd.Series
    position: pd.Series
    trades: list[Trade] = field(default_factory=list)
    start_capital: float = 0.0
    fee_bps: float = 0.0
    slippage_bps: float = 0.0


def run_backtest(
    df: pd.DataFrame,
    target_position: pd.Series,
    start_capital: float = 10_000.0,
    fee_bps: float = 10.0,        # 0.10% taker fee (Binance default)
    slippage_bps: float = 5.0,    # 0.05% assumed slippage on market fills
) -> BacktestResult:
    close = df["close"].reset_index(drop=True)
    target = target_position.reset_index(drop=True).astype(float)

    # Position held during each bar = target decided on the previous bar.
    pos_held = target.shift(1).fillna(0.0)

    bar_ret = close.pct_change().fillna(0.0)
    gross_ret = pos_held * bar_ret

    # Cost charged on change of exposure (turnover), per side.
    cost_rate = (fee_bps + slippage_bps) / 10_000.0
    turnover = pos_held.diff().abs().fillna(pos_held.abs())
    cost = turnover * cost_rate

    net_ret = gross_ret - cost
    equity = (1.0 + net_ret).cumprod() * start_capital

    # Reconstruct per-trade ledger from entry/exit transitions.
    times = df["open_time"].reset_index(drop=True)
    trades: list[Trade] = []
    prev = 0.0
    entry_idx: int | None = None
    for i in range(len(pos_held)):
        cur = pos_held.iloc[i]
        if prev == 0.0 and cur == 1.0:        # entered this bar
            entry_idx = i
        elif prev == 1.0 and cur == 0.0 and entry_idx is not None:  # exited
            entry_eq = equity.iloc[entry_idx - 1] if entry_idx > 0 else start_capital
            trades.append(
                Trade(times.iloc[entry_idx], times.iloc[i], entry_eq, equity.iloc[i])
            )
            entry_idx = None
        prev = cur
    if entry_idx is not None:  # position still open at end of data
        entry_eq = equity.iloc[entry_idx - 1] if entry_idx > 0 else start_capital
        trades.append(
            Trade(times.iloc[entry_idx], times.iloc[-1], entry_eq, equity.iloc[-1])
        )

    equity.index = df["open_time"].values
    net_ret.index = df["open_time"].values
    pos_held.index = df["open_time"].values

    return BacktestResult(
        equity=equity,
        net_ret=net_ret,
        position=pos_held,
        trades=trades,
        start_capital=start_capital,
        fee_bps=fee_bps,
        slippage_bps=slippage_bps,
    )
