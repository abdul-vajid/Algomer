"""Apply Supabase SQL migrations over DATABASE_URL, in filename order.

Simple, dependency-light applier for early development (the Supabase CLI is the
canonical tool once the team grows). Tracks applied files in a
`schema_migrations` table so reruns are idempotent and safe.

Usage:
    python -m backend.scripts.apply_migrations            # apply pending
    python -m backend.scripts.apply_migrations --list     # show status only
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

from backend.app.core.db import conn_kwargs

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"


def _ensure_tracking(conn: psycopg.Connection) -> set[str]:
    conn.execute(
        """
        create table if not exists schema_migrations (
            filename   text primary key,
            applied_at timestamptz not null default now()
        );
        """
    )
    conn.commit()
    rows = conn.execute("select filename from schema_migrations").fetchall()
    return {r[0] for r in rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="show status, apply nothing")
    args = ap.parse_args()

    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        sys.exit(f"No migrations in {MIGRATIONS_DIR}")

    with psycopg.connect(**conn_kwargs(), autocommit=False) as conn:
        applied = _ensure_tracking(conn)

        for f in files:
            status = "applied" if f.name in applied else "PENDING"
            print(f"  [{status:>7}] {f.name}")
        if args.list:
            return

        pending = [f for f in files if f.name not in applied]
        if not pending:
            print("\nNothing to apply — database is up to date.")
            return

        for f in pending:
            print(f"\nApplying {f.name} ...")
            sql = f.read_text()
            try:
                # Whole-file execute handles dollar-quoted function bodies.
                conn.execute(sql)  # type: ignore[arg-type]
                conn.execute(
                    "insert into schema_migrations (filename) values (%s)", (f.name,)
                )
                conn.commit()
                print(f"  ok: {f.name}")
            except Exception as exc:
                conn.rollback()
                sys.exit(f"  FAILED on {f.name}: {exc}")

        print("\nDone.")


if __name__ == "__main__":
    main()
