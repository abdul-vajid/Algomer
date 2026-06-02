"""Edge-validation study — the decision gate (TDD §16, step 2).

Fetches real Binance OHLCV and asks one question: do the PRD's candidate
rule-based strategies beat buy-and-hold *after* realistic fees and slippage?

Run:
    python -m research.run_edge_study
    python -m research.run_edge_study --symbols BTCUSDT ETHUSDT --timeframe 1d --days 1095
"""

from __future__ import annotations

import argparse

import pandas as pd

from research.edge_study.backtest import run_backtest
from research.edge_study.data import fetch_ohlcv
from research.edge_study.metrics import compute_metrics
from research.edge_study.strategies import STRATEGIES

DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]


def study_symbol(symbol: str, timeframe: str, days: int, fee_bps: float, slip_bps: float):
    df = fetch_ohlcv(symbol, timeframe, days)
    rows = []
    for name, fn in STRATEGIES.items():
        target = fn(df)
        result = run_backtest(df, target, fee_bps=fee_bps, slippage_bps=slip_bps)
        m = compute_metrics(result, timeframe)
        rows.append({"Strategy": name, **m.as_row()})
    table = pd.DataFrame(rows).set_index("Strategy")
    return df, table


def main() -> None:
    ap = argparse.ArgumentParser(description="Algomer edge-validation study")
    ap.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS)
    ap.add_argument("--timeframe", default="1d")
    ap.add_argument("--days", type=int, default=1095)  # ~3 years
    ap.add_argument("--fee-bps", type=float, default=10.0)
    ap.add_argument("--slippage-bps", type=float, default=5.0)
    args = ap.parse_args()

    print("=" * 78)
    print("ALGOMER — EDGE VALIDATION STUDY")
    print(f"timeframe={args.timeframe}  days={args.days}  "
          f"fees={args.fee_bps}bps  slippage={args.slippage_bps}bps  "
          f"(round-trip cost ≈ {2*(args.fee_bps+args.slippage_bps)/100:.2f}%)")
    print("=" * 78)

    beat_count = {name: 0 for name in STRATEGIES}
    n = 0
    for symbol in args.symbols:
        try:
            df, table = study_symbol(
                symbol, args.timeframe, args.days, args.fee_bps, args.slippage_bps
            )
        except Exception as exc:  # network / data issues shouldn't kill the run
            print(f"\n[{symbol}] skipped: {exc}")
            continue
        n += 1
        period = f"{df['open_time'].iloc[0].date()} -> {df['open_time'].iloc[-1].date()}"
        print(f"\n### {symbol}   ({len(df)} candles, {period})")
        print(table.to_string())

        bh = table.loc["Buy & Hold", "Return %"]
        for name in STRATEGIES:
            if name == "Buy & Hold":
                continue
            if table.loc[name, "Return %"] > bh:
                beat_count[name] += 1

    if n:
        print("\n" + "=" * 78)
        print(f"VERDICT — strategies beating Buy & Hold (net of costs), across {n} symbol(s):")
        for name in STRATEGIES:
            if name == "Buy & Hold":
                continue
            print(f"  {name:<32} {beat_count[name]}/{n}")
        print("=" * 78)
        print("Reminder: beating buy-and-hold on a handful of symbols over one "
              "regime is NOT proof of edge. Treat a 'no' as decisive and a "
              "'yes' as a hypothesis to stress-test (walk-forward, more symbols,\n"
              "more regimes, parameter sensitivity) before building on it.")


if __name__ == "__main__":
    main()
