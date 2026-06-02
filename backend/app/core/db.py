"""Direct Postgres access for the trusted backend/worker (TDD §4).

Parses DATABASE_URL into psycopg connection kwargs, tolerant of un-encoded
special characters in the password (e.g. '@', ':') and never logging it. This
is the privileged path used by ingestion, backtests, and the trade ledger —
equivalent to the Supabase secret key (it bypasses RLS by connecting as the
database owner).
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]  # repo root


def env(key: str, default: str | None = None) -> str | None:
    return dotenv_values(ROOT / ".env").get(key, default)


def supabase_url() -> str:
    url = env("SUPABASE_URL") or env("NEXT_PUBLIC_SUPABASE_URL")
    if not url:
        raise SystemExit("SUPABASE_URL / NEXT_PUBLIC_SUPABASE_URL not found in .env")
    return url.rstrip("/")


def supabase_secret() -> str:
    key = env("SUPABASE_SECRET_KEY")
    if not key:
        raise SystemExit("SUPABASE_SECRET_KEY not found in .env")
    return key


def conn_kwargs() -> dict:
    url = env("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL not found in .env")
    for scheme in ("postgresql://", "postgres://"):
        if url.startswith(scheme):
            rest = url[len(scheme):]
            break
    else:
        raise SystemExit("DATABASE_URL must start with postgresql://")

    netloc, _, path_q = rest.partition("/")
    dbname = path_q.split("?")[0] or "postgres"
    userinfo, sep, hostport = netloc.rpartition("@")  # last '@' = host boundary
    if not sep:
        raise SystemExit("DATABASE_URL missing credentials")
    user, _, password = userinfo.partition(":")
    host, _, port = hostport.partition(":")
    return {
        "host": host,
        "port": int(port or 5432),
        "user": unquote(user),
        "password": unquote(password),
        "dbname": dbname or "postgres",
        "sslmode": "require",
    }


def connect(autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(**conn_kwargs(), autocommit=autocommit)
