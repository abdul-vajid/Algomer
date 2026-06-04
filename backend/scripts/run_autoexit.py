"""Close any paper position that hit its stop / target / liquidation — for all
users. Run frequently so exits fire even when no one has the page open.

    python -m backend.scripts.run_autoexit

Cron (every minute):
    * * * * * cd /path/to/algomer && .venv/bin/python -m backend.scripts.run_autoexit
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.core.db import connect
from backend.app.services.positions import auto_exit


def main() -> None:
    with connect() as conn:
        n = auto_exit(conn, None)  # all users
    if n:
        print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] auto-exited {n} position(s)")


if __name__ == "__main__":
    main()
