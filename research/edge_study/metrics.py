"""Performance metrics (PRD §6 F4, FR-BT-002).

Computed from the backtest equity curve and per-trade ledger. Sharpe is
annualised from per-bar returns using the bar count per year for the timeframe.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .backtest import BacktestResult
from .data import BARS_PER_YEAR


@dataclass
class Metrics:
    total_return_pct: float
    net_profit: float
    cagr_pct: float
    sharpe: float
    max_drawdown_pct: float
    win_rate_pct: float
    profit_factor: float
    num_trades: int
    time_in_market_pct: float

    def as_row(self) -> dict:
        return {
            "Return %": round(self.total_return_pct, 1),
            "CAGR %": round(self.cagr_pct, 1),
            "Sharpe": round(self.sharpe, 2),
            "MaxDD %": round(self.max_drawdown_pct, 1),
            "Win %": round(self.win_rate_pct, 1),
            "PF": round(self.profit_factor, 2),
            "Trades": self.num_trades,
            "In-Mkt %": round(self.time_in_market_pct, 0),
        }


def compute_metrics(result: BacktestResult, timeframe: str) -> Metrics:
    eq = result.equity
    net_ret = result.net_ret

    total_return = eq.iloc[-1] / result.start_capital - 1.0
    net_profit = eq.iloc[-1] - result.start_capital

    # CAGR from elapsed wall-clock time.
    elapsed_days = pd.Timedelta(eq.index[-1] - eq.index[0]).total_seconds() / 86_400.0
    years = max(elapsed_days / 365.0, 1e-9)
    cagr = (eq.iloc[-1] / result.start_capital) ** (1.0 / years) - 1.0

    # Annualised Sharpe (risk-free = 0) from per-bar net returns.
    bpy = BARS_PER_YEAR.get(timeframe, 365)
    std = net_ret.std()
    sharpe = float(net_ret.mean() / std * np.sqrt(bpy)) if std > 0 else 0.0

    # Max drawdown off the equity curve.
    running_max = eq.cummax()
    drawdown = eq / running_max - 1.0
    max_dd = float(drawdown.min())

    # Trade-level stats. Profit factor is currency-based (gross $ won / lost),
    # consistent with avg win/avg loss — not a sum of percentage returns.
    trade_rets = [t.ret for t in result.trades]
    win_rate = (sum(1 for r in trade_rets if r > 0) / len(trade_rets) * 100.0) if trade_rets else 0.0
    pnls = [t.pnl for t in result.trades]
    gross_win = sum(p for p in pnls if p > 0)
    gross_loss = abs(sum(p for p in pnls if p < 0))
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf")

    time_in_market = float((result.position != 0).mean() * 100.0)

    return Metrics(
        total_return_pct=total_return * 100.0,
        net_profit=net_profit,
        cagr_pct=cagr * 100.0,
        sharpe=sharpe,
        max_drawdown_pct=max_dd * 100.0,
        win_rate_pct=win_rate,
        profit_factor=profit_factor,
        num_trades=len(result.trades),
        time_in_market_pct=time_in_market,
    )
