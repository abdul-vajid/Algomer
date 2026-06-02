"""Evaluate all enabled alerts and record notifications. Run on a schedule.

    python -m backend.scripts.run_scanner

Cron (every 2 min):
    */2 * * * * cd /path/to/algomer && .venv/bin/python -m backend.scripts.run_scanner
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.core.db import connect
from backend.app.services.alerts import scan_all


def main() -> None:
    with connect() as conn:
        fired = scan_all(conn)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[{now}] scan complete — {len(fired)} alert(s) fired")
    for m in fired:
        print(f"  • {m}")


if __name__ == "__main__":
    main()
