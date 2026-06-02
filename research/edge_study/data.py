"""Fetch OHLCV candles from Binance's public REST API.

No API key required — uses the public /api/v3/klines endpoint. Results are
cached on disk (CSV) so repeated runs are fast and reproducible offline.

Mirrors the ingestion contract in TDD §7: candles stored ascending by open
time, UTC timestamps, idempotent (cache keyed by symbol/timeframe/range).
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://api.binance.com/api/v3/klines"
CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"

# Binance interval -> milliseconds, for pagination math.
_INTERVAL_MS = {
    "1m": 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "1h": 60 * 60_000,
    "4h": 4 * 60 * 60_000,
    "1d": 24 * 60 * 60_000,
}

# Approx. number of candles per year — used to annualise Sharpe (metrics.py).
BARS_PER_YEAR = {
    "1m": 525_600,
    "5m": 105_120,
    "15m": 35_040,
    "1h": 8_760,
    "4h": 2_190,
    "1d": 365,
}


def _cache_path(symbol: str, timeframe: str, days: int) -> Path:
    return CACHE_DIR / f"{symbol}_{timeframe}_{days}d.csv"


def fetch_ohlcv(
    symbol: str = "BTCUSDT",
    timeframe: str = "1d",
    days: int = 730,
    use_cache: bool = True,
) -> pd.DataFrame:
    """Return a DataFrame of OHLCV candles, ascending by open_time.

    Columns: open_time (UTC), open, high, low, close, volume.
    """
    if timeframe not in _INTERVAL_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    cache = _cache_path(symbol, timeframe, days)
    if use_cache and cache.exists():
        df = pd.read_csv(cache, parse_dates=["open_time"])
        return df

    interval_ms = _INTERVAL_MS[timeframe]
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - days * 86_400_000

    rows: list[list] = []
    cursor = start_ms
    while cursor < end_ms:
        resp = requests.get(
            BASE_URL,
            params={
                "symbol": symbol,
                "interval": timeframe,
                "startTime": cursor,
                "limit": 1000,
            },
            timeout=20,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        rows.extend(batch)
        # Advance cursor past the last candle's open time.
        cursor = batch[-1][0] + interval_ms
        if len(batch) < 1000:
            break
        time.sleep(0.25)  # be polite to the public endpoint

    if not rows:
        raise RuntimeError(f"No data returned for {symbol} {timeframe}")

    df = pd.DataFrame(
        rows,
        columns=[
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "qav", "trades", "tbav", "tqav", "ignore",
        ],
    )
    df = df[["open_time", "open", "high", "low", "close", "volume"]].copy()
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)
    df = df.drop_duplicates(subset="open_time").sort_values("open_time")
    df = df.reset_index(drop=True)

    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache, index=False)

    return df
