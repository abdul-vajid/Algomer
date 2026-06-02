"""Read-only sanity check that the schema + RLS applied correctly."""

from __future__ import annotations

from backend.scripts.apply_migrations import _conn_kwargs

import psycopg

EXPECTED_TABLES = {
    "profiles", "symbols", "ohlcv", "strategies", "strategy_versions",
    "signals", "backtest_runs", "paper_accounts", "trades",
    "exchange_accounts", "audit_log",
}


def main() -> None:
    with psycopg.connect(**_conn_kwargs()) as conn:
        rows = conn.execute(
            """
            select tablename, rowsecurity
            from pg_tables where schemaname = 'public'
            order by tablename
            """
        ).fetchall()
        tables = {t for t, _ in rows}
        rls_off = [t for t, sec in rows if t in EXPECTED_TABLES and not sec]

        print("Tables in public:")
        for t, sec in rows:
            mark = "RLS" if sec else "no-RLS"
            star = " *" if t in EXPECTED_TABLES else ""
            print(f"  {t:<22} [{mark}]{star}")

        missing = EXPECTED_TABLES - tables
        print("\nResult:")
        print(f"  expected tables present : {len(EXPECTED_TABLES - missing)}/{len(EXPECTED_TABLES)}")
        if missing:
            print(f"  MISSING: {sorted(missing)}")
        if rls_off:
            print(f"  RLS OFF (should be on): {rls_off}")
        if not missing and not rls_off:
            print("  OK — all expected tables present with RLS enabled.")


if __name__ == "__main__":
    main()
