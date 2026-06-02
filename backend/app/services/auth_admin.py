"""Minimal Supabase Auth admin helper (server-side, secret key).

Used only to provision a demo user so the backtest pipeline can be exercised
end-to-end before the real auth/signup flow exists. Reads existing users
directly from auth.users (the postgres role can), and creates via the Auth
Admin REST API (the only supported way to mint an auth user).
"""

from __future__ import annotations

import requests

from ..core.db import connect, supabase_secret, supabase_url


def get_or_create_user(email: str, password: str) -> str:
    """Return the auth.users id for `email`, creating the user if absent."""
    with connect() as conn:
        row = conn.execute(
            "select id from auth.users where email = %s", (email,)
        ).fetchone()
        if row:
            return str(row[0])

    secret = supabase_secret()
    resp = requests.post(
        f"{supabase_url()}/auth/v1/admin/users",
        headers={
            "apikey": secret,
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/json",
        },
        json={"email": email, "password": password, "email_confirm": True},
        timeout=20,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Failed to create user ({resp.status_code}): {resp.text[:300]}"
        )
    return resp.json()["id"]
