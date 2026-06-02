"""Step all active paper-trading accounts forward. Run on a schedule.

    python -m backend.scripts.run_paper

Cron (every 5 min):
    */5 * * * * cd /path/to/algomer && .venv/bin/python -m backend.scripts.run_paper
"""

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.core.db import connect
from backend.app.services.paper import step_all


def main() -> None:
    with connect() as conn:
        actions = step_all(conn)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"[{now}] paper step — {len(actions)} action(s)")
    for a in actions:
        print(f"  • {a}")


if __name__ == "__main__":
    main()
