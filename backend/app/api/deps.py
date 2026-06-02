"""FastAPI dependencies: DB connection + Supabase-Auth user verification.

Auth model: the frontend authenticates with Supabase directly and sends the
user's access token as `Authorization: Bearer <jwt>`. We verify it by asking
Supabase (`GET /auth/v1/user`), which works regardless of the token's signing
algorithm. (Optimization path: verify locally against the project JWKS.)

The backend connects to Postgres as the owner role, which BYPASSES RLS — so
every query MUST filter by the authenticated user's id itself. RLS is the
frontend's safety net; explicit `where user_id = …` is the backend's.
"""

from __future__ import annotations

from typing import Iterator, Optional

import psycopg
import requests
from fastapi import Depends, Header, HTTPException, status

from ..core.db import connect, env, supabase_url


def get_conn() -> Iterator[psycopg.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def _publishable_key() -> str:
    return (
        env("SUPABASE_PUBLISHABLE_KEY")
        or env("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
        or ""
    )


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        resp = requests.get(
            f"{supabase_url()}/auth/v1/user",
            headers={"apikey": _publishable_key(), "Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except requests.RequestException:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Auth check failed")
    if resp.status_code != 200:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    u = resp.json()
    return {"id": u["id"], "email": u.get("email")}


CurrentUser = Depends(get_current_user)
DbConn = Depends(get_conn)
