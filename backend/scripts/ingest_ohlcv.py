"""Seed symbols and backfill OHLCV into Supabase (FR-MKT-001/002).

Usage:
    python -m backend.scripts.ingest_ohlcv                       # 1d, ~3y, curated symbols
    python -m backend.scripts.ingest_ohlcv --timeframe 1h --days 365
    python -m backend.scripts.ingest_ohlcv --symbols BTC/USDT ETH/USDT
"""

from __future__ import annotations

import argparse

from backend.app.core.db import connect
from backend.app.services.market_data import (
    DEFAULT_SYMBOLS,
    backfill,
    seed_symbols,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeframe", default="1d")
    ap.add_argument("--days", type=int, default=1095)
    ap.add_argument("--symbols", nargs="+", help="canonical names; default = all curated")
    args = ap.parse_args()

    ex_by_canonical = {c: ex for c, ex, _, _ in DEFAULT_SYMBOLS}

    with connect() as conn:
        print("Seeding symbols ...")
        ids = seed_symbols(conn)
        print(f"  {len(ids)} symbols in table.")

        targets = args.symbols or [c for c, *_ in DEFAULT_SYMBOLS]
        print(f"\nBackfilling {args.timeframe} for {len(targets)} symbol(s), "
              f"~{args.days} days:")
        total = 0
        for canonical in targets:
            if canonical not in ids or canonical not in ex_by_canonical:
                print(f"  {canonical:<10} skipped (unknown symbol)")
                continue
            n = backfill(
                conn, canonical, ex_by_canonical[canonical],
                ids[canonical], args.timeframe, args.days,
            )
            total += n
            print(f"  {canonical:<10} {n:>6} candles")

        # Summary read-back.
        with conn.cursor() as cur:
            cur.execute(
                """
                select s.canonical, o.timeframe, count(*),
                       min(o.open_time)::date, max(o.open_time)::date
                from ohlcv o join symbols s on s.id = o.symbol_id
                group by s.canonical, o.timeframe
                order by s.canonical, o.timeframe
                """
            )
            print(f"\nIngested {total} candles this run. OHLCV table now holds:")
            for canonical, tf, cnt, lo, hi in cur.fetchall():
                print(f"  {canonical:<10} {tf:<4} {cnt:>6}  {lo} -> {hi}")


if __name__ == "__main__":
    main()
