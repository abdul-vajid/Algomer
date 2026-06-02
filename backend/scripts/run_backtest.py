"""Run a backtest on stored candles and persist it (FR-BT-001/002/009).

Uses a demo user so the pipeline works before the real signup flow exists.

Usage:
    python -m backend.scripts.run_backtest --symbol BTC/USDT --rule ema_crossover --fast 9 --slow 21
    python -m backend.scripts.run_backtest --symbol SOL/USDT --rule macd_crossover
"""

from __future__ import annotations

import argparse

from backend.app.core.db import connect
from backend.app.services.auth_admin import get_or_create_user
from backend.app.services.backtest import BacktestConfig, run_and_persist

DEMO_EMAIL = "demo@algomer.app"
DEMO_PASSWORD = "Algomer-demo-0001"  # demo only; delete this user anytime


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="BTC/USDT")
    ap.add_argument("--timeframe", default="1d")
    ap.add_argument("--rule", default="ema_crossover",
                    choices=["buy_and_hold", "ema_crossover", "macd_crossover", "rsi_reversion"])
    ap.add_argument("--fast", type=int)
    ap.add_argument("--slow", type=int)
    ap.add_argument("--signal", type=int)
    ap.add_argument("--period", type=int)
    ap.add_argument("--start-capital", type=float, default=10_000.0)
    ap.add_argument("--fee-bps", type=float, default=10.0)
    ap.add_argument("--slippage-bps", type=float, default=5.0)
    ap.add_argument("--user-id", help="auth.users id; default = demo user")
    args = ap.parse_args()

    params = {k: v for k, v in {
        "fast": args.fast, "slow": args.slow,
        "signal": args.signal, "period": args.period,
    }.items() if v is not None}

    cfg = BacktestConfig(
        symbol=args.symbol, timeframe=args.timeframe, rule=args.rule,
        params=params, start_capital=args.start_capital,
        fee_bps=args.fee_bps, slippage_bps=args.slippage_bps,
    )

    user_id = args.user_id or get_or_create_user(DEMO_EMAIL, DEMO_PASSWORD)
    print(f"User: {user_id}")
    print(f"Config: {cfg.snapshot()}")

    with connect() as conn:
        run_id, m = run_and_persist(conn, user_id, cfg)

    print(f"\nPersisted backtest_run {run_id}")
    print("  " + "  ".join(f"{k}={v}" for k, v in m.as_row().items()))


if __name__ == "__main__":
    main()
