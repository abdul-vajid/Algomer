"""Binance -> Supabase OHLCV ingestion (FR-MKT-001..006, TDD §7).

Fetches klines from Binance's public REST API and upserts them into Supabase
Postgres. Idempotent: the (symbol_id, timeframe, open_time) primary key means
re-ingesting a range updates in place rather than duplicating (FR-MKT-004).

Connects directly to Postgres (the trusted worker path), not via the REST API,
so bulk upserts are efficient.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import psycopg
import requests

from ..core.db import env

BINANCE_BASE = env("BINANCE_BASE_URL", "https://api.binance.com")

_INTERVAL_MS = {
    "1m": 60_000, "5m": 300_000, "15m": 900_000,
    "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000,
}

# Curated starter universe (FRD §17: small list, not all Binance pairs).
# (canonical, exchange_sym, base, quote)
DEFAULT_SYMBOLS: list[tuple[str, str, str, str]] = [
    ("BTC/USDT", "BTCUSDT", "BTC", "USDT"),
    ("ETH/USDT", "ETHUSDT", "ETH", "USDT"),
    ("BNB/USDT", "BNBUSDT", "BNB", "USDT"),
    ("SOL/USDT", "SOLUSDT", "SOL", "USDT"),
    ("XRP/USDT", "XRPUSDT", "XRP", "USDT"),
    ("ADA/USDT", "ADAUSDT", "ADA", "USDT"),
    ("POL/USDT", "POLUSDT", "POL", "USDT"),   # Polygon (post-MATIC migration)
    ("DOGE/USDT", "DOGEUSDT", "DOGE", "USDT"),
    ("AVAX/USDT", "AVAXUSDT", "AVAX", "USDT"),
    ("LINK/USDT", "LINKUSDT", "LINK", "USDT"),
    ("DOT/USDT", "DOTUSDT", "DOT", "USDT"),
    ("TRX/USDT", "TRXUSDT", "TRX", "USDT"),
    ("LTC/USDT", "LTCUSDT", "LTC", "USDT"),
    ("ATOM/USDT", "ATOMUSDT", "ATOM", "USDT"),
    ("TON/USDT", "TONUSDT", "TON", "USDT"),
]


def _ticker_fields(t: dict) -> dict:
    return {
        "price": float(t["lastPrice"]),
        "change_pct_24h": float(t["priceChangePercent"]),
        "high_24h": float(t["highPrice"]),
        "low_24h": float(t["lowPrice"]),
    }


def fetch_ticker(exchange_sym: str) -> dict:
    """Live 24h ticker from Binance (real-time, public). Always-current price."""
    resp = requests.get(
        f"{BINANCE_BASE}/api/v3/ticker/24hr",
        params={"symbol": exchange_sym},
        timeout=10,
    )
    resp.raise_for_status()
    return _ticker_fields(resp.json())


def fetch_tickers(exchange_syms: list[str]) -> dict[str, dict]:
    """Live tickers for many symbols in one request (for the watchlist)."""
    import json

    resp = requests.get(
        f"{BINANCE_BASE}/api/v3/ticker/24hr",
        # Binance rejects spaces in the JSON array — use compact separators.
        params={"symbols": json.dumps(exchange_syms, separators=(",", ":"))},
        timeout=15,
    )
    resp.raise_for_status()
    return {t["symbol"]: _ticker_fields(t) for t in resp.json()}


def seed_symbols(conn: psycopg.Connection) -> dict[str, int]:
    """Upsert the curated symbol list; return {canonical: symbol_id}."""
    with conn.cursor() as cur:
        for canonical, ex_sym, base, quote in DEFAULT_SYMBOLS:
            cur.execute(
                """
                insert into symbols (canonical, exchange, exchange_sym, base, quote)
                values (%s, 'binance', %s, %s, %s)
                on conflict (canonical) do update
                    set exchange_sym = excluded.exchange_sym, active = true
                """,
                (canonical, ex_sym, base, quote),
            )
        conn.commit()
        cur.execute("select canonical, id from symbols")
        return {row[0]: row[1] for row in cur.fetchall()}


def fetch_klines(exchange_sym: str, timeframe: str, days: int) -> list[tuple]:
    """Return rows (open_time, open, high, low, close, volume), ascending."""
    if timeframe not in _INTERVAL_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    interval_ms = _INTERVAL_MS[timeframe]
    end_ms = int(time.time() * 1000)
    cursor = end_ms - days * 86_400_000

    out: list[tuple] = []
    while cursor < end_ms:
        resp = requests.get(
            f"{BINANCE_BASE}/api/v3/klines",
            params={"symbol": exchange_sym, "interval": timeframe,
                    "startTime": cursor, "limit": 1000},
            timeout=20,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for k in batch:
            out.append((
                datetime.fromtimestamp(k[0] / 1000, tz=timezone.utc),
                float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]),
            ))
        cursor = batch[-1][0] + interval_ms
        if len(batch) < 1000:
            break
        time.sleep(0.25)  # be polite to the public endpoint
    return out


def upsert_ohlcv(
    conn: psycopg.Connection, symbol_id: int, timeframe: str, rows: list[tuple]
) -> int:
    """Idempotent bulk upsert. Returns number of rows written."""
    if not rows:
        return 0
    params = [(symbol_id, timeframe, *r) for r in rows]
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into ohlcv
                (symbol_id, timeframe, open_time, open, high, low, close, volume)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (symbol_id, timeframe, open_time) do update set
                open = excluded.open, high = excluded.high, low = excluded.low,
                close = excluded.close, volume = excluded.volume
            """,
            params,
        )
    conn.commit()
    return len(params)


def backfill(
    conn: psycopg.Connection, canonical: str, exchange_sym: str,
    symbol_id: int, timeframe: str, days: int,
) -> int:
    rows = fetch_klines(exchange_sym, timeframe, days)
    return upsert_ohlcv(conn, symbol_id, timeframe, rows)


def fetch_klines_range(exchange_sym: str, timeframe: str, start_ms: int, end_ms: int) -> list[tuple]:
    """Fetch klines for an explicit [start_ms, end_ms) window, ascending."""
    interval_ms = _INTERVAL_MS[timeframe]
    out: list[tuple] = []
    cursor = start_ms
    while cursor < end_ms:
        resp = requests.get(
            f"{BINANCE_BASE}/api/v3/klines",
            params={"symbol": exchange_sym, "interval": timeframe,
                    "startTime": int(cursor), "endTime": int(end_ms), "limit": 1000},
            timeout=20,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for k in batch:
            out.append((
                datetime.fromtimestamp(k[0] / 1000, tz=timezone.utc),
                float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]),
            ))
        cursor = batch[-1][0] + interval_ms
        if len(batch) < 1000:
            break
        time.sleep(0.2)
    return out


def load_candles_window(
    conn: psycopg.Connection, symbol: str, timeframe: str,
    limit: int = 200, before_iso: str | None = None,
) -> list[tuple]:
    """Return up to `limit` candles ending before `before_iso` (or now),
    ascending. Acts as a fetch-through cache: if the window isn't fully in the
    DB (older history not yet ingested, or the latest candles are stale), it
    fetches that window from Binance, stores it, then serves from the DB.
    """
    if timeframe not in _INTERVAL_MS:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    row = conn.execute(
        "select id, exchange_sym from symbols where canonical = %s", (symbol,)
    ).fetchone()
    if not row:
        raise ValueError(f"Unknown symbol: {symbol}")
    symbol_id, exchange_sym = row

    interval_ms = _INTERVAL_MS[timeframe]
    if before_iso:
        end_ms = int(datetime.fromisoformat(before_iso.replace("Z", "+00:00")).timestamp() * 1000)
    else:
        end_ms = int(time.time() * 1000)
    start_ms = end_ms - limit * interval_ms
    start_dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
    end_dt = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc)

    cnt = conn.execute(
        "select count(*) from ohlcv where symbol_id=%s and timeframe=%s "
        "and open_time >= %s and open_time < %s",
        (symbol_id, timeframe, start_dt, end_dt),
    ).fetchone()[0]
    if cnt < limit:  # window not fully cached — pull it from Binance
        rows = fetch_klines_range(exchange_sym, timeframe, start_ms, end_ms)
        if rows:
            upsert_ohlcv(conn, symbol_id, timeframe, rows)

    res = conn.execute(
        "select open_time, open, high, low, close, volume from ohlcv "
        "where symbol_id=%s and timeframe=%s and open_time < %s "
        "order by open_time desc limit %s",
        (symbol_id, timeframe, end_dt, limit),
    ).fetchall()
    res.reverse()
    return res
