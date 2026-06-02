"""Generate signals for stored candles and persist them (FR-SIG-006).

Runs every rule across the curated symbols on the chosen timeframe and upserts
the most recent candles' signals.

Usage:
    python -m backend.scripts.generate_signals
    python -m backend.scripts.generate_signals --timeframe 1d --lookback 365
    python -m backend.scripts.generate_signals --symbols BTC/USDT --rules rsi ema_crossover
"""

from __future__ import annotations

import argparse

from backend.app.core.db import connect
from backend.app.services.backtest import load_ohlcv
from backend.app.services.signals import DEFAULT_PARAMS, RULES, generate_and_store


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeframe", default="1d")
    ap.add_argument("--lookback", type=int, default=180, help="candles to upsert per rule")
    ap.add_argument("--symbols", nargs="+", help="canonical names; default = all seeded")
    ap.add_argument("--rules", nargs="+", choices=list(RULES), help="default = all rules")
    args = ap.parse_args()

    rules = args.rules or list(RULES)

    with connect() as conn:
        symbols = args.symbols or [
            r[0] for r in conn.execute("select canonical from symbols order by canonical").fetchall()
        ]
        total = 0
        for canonical in symbols:
            try:
                symbol_id, df = load_ohlcv(conn, canonical, args.timeframe)
            except ValueError as exc:
                print(f"  {canonical:<10} skipped: {exc}")
                continue
            line = []
            for rule in rules:
                n = generate_and_store(
                    conn, symbol_id, args.timeframe, rule, df,
                    DEFAULT_PARAMS[rule], args.lookback,
                )
                total += n
                # show the latest signal for a quick gut-check
                latest = conn.execute(
                    """
                    select signal, confidence from signals
                    where symbol_id = %s and timeframe = %s and rule = %s
                    order by candle_close desc limit 1
                    """,
                    (symbol_id, args.timeframe, rule),
                ).fetchone()
                line.append(f"{rule}={latest[0]}({latest[1]})" if latest else f"{rule}=-")
            print(f"  {canonical:<10} " + "  ".join(line))

        print(f"\nUpserted {total} signal rows across {len(symbols)} symbol(s), "
              f"{len(rules)} rule(s).")


if __name__ == "__main__":
    main()
