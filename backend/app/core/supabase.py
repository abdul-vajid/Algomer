"""Supabase client factory.

Two distinct clients, by privilege:

- `service_client()` uses the SECRET key and bypasses RLS. Use it ONLY in
  trusted backend code (data ingestion, persisting backtests/trades, audit
  writes). Never expose it or its key to the client.

- A user-scoped client is created per-request from the caller's JWT so that
  RLS applies; the backend rarely needs this (the Next.js app talks to Supabase
  directly with the publishable key for user reads).
"""

from __future__ import annotations

from functools import lru_cache

from supabase import Client, create_client

from .config import get_settings


@lru_cache
def service_client() -> Client:
    """Backend client using the secret key (bypasses RLS). Trusted code only."""
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_secret_key)
