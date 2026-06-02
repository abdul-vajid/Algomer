"""Keep market data fresh — run on a schedule (cron / scheduler).

Re-ingests the latest candles (idempotent upserts touch only recent rows) and
regenerates signals so the app always shows current data. Designed to be cheap
enough to run every few minutes.

    python -m backend.scripts.refresh_market
    python -m backend.scripts.refresh_market --timeframes 1h 1d

Schedule example (every 5 min) via cron:
    */5 * * * * cd /path/to/algomer && .venv/bin/python -m backend.scripts.refresh_market
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from backend.app.core.db import connect
from backend.app.services.backtest import load_ohlcv
from backend.app.services.market_data import DEFAULT_SYMBOLS, backfill, seed_symbols
from backend.app.services.signals import DEFAULT_PARAMS, RULES, generate_and_store

# Small recent windows — enough to refresh the latest candles cheaply.
DAYS_BY_TF = {"1m": 1, "5m": 2, "15m": 3, "1h": 3, "4h": 10, "1d": 5}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeframes", nargs="+", default=["1m", "5m", "15m", "1h", "4h", "1d"])
    ap.add_argument("--signal-lookback", type=int, default=30)
    args = ap.parse_args()

    ex_by_canonical = {c: ex for c, ex, _, _ in DEFAULT_SYMBOLS}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[{now}] refreshing {args.timeframes} ...")

    with connect() as conn:
        ids = seed_symbols(conn)
        candles = 0
        for tf in args.timeframes:
            days = DAYS_BY_TF.get(tf, 3)
            for canonical, ex in ex_by_canonical.items():
                if canonical in ids:
                    candles += backfill(conn, canonical, ex, ids[canonical], tf, days)

        # regenerate signals (daily timeframe drives the Signals page)
        sigs = 0
        for canonical, sid in ids.items():
            try:
                _, df = load_ohlcv(conn, canonical, "1d")
            except ValueError:
                continue
            for rule in RULES:
                sigs += generate_and_store(
                    conn, sid, "1d", rule, df, DEFAULT_PARAMS[rule], args.signal_lookback
                )

    print(f"  refreshed {candles} candles, {sigs} signals.")


if __name__ == "__main__":
    main()
