"""End-to-end smoke test of the API using FastAPI's in-process TestClient.

Signs in the demo user for a real Supabase access token, then exercises the
endpoints — including verifying that auth is actually enforced.

    python -m backend.scripts.smoke_api
"""

from __future__ import annotations

import sys

import requests
from fastapi.testclient import TestClient

from backend.app.core.db import env, supabase_url
from backend.app.main import app
from backend.app.services.auth_admin import get_or_create_user

DEMO_EMAIL = "demo@algomer.app"
DEMO_PASSWORD = "Algomer-demo-0001"


def _get_token() -> str:
    get_or_create_user(DEMO_EMAIL, DEMO_PASSWORD)  # ensure exists
    apikey = env("SUPABASE_PUBLISHABLE_KEY") or env("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
    r = requests.post(
        f"{supabase_url()}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": apikey, "Content-Type": "application/json"},
        json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        timeout=15,
    )
    if r.status_code != 200:
        sys.exit(f"Could not sign in demo user: {r.status_code} {r.text[:200]}")
    return r.json()["access_token"]


def main() -> None:
    client = TestClient(app)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

    print("Health:")
    r = client.get("/healthz"); check("GET /healthz", r.status_code == 200)
    r = client.get("/readyz")
    check("GET /readyz db ok", r.status_code == 200 and r.json().get("db") == "ok", r.json().get("status", ""))

    print("\nAuth enforcement:")
    r = client.get("/api/v1/market/symbols")
    check("symbols without token -> 401", r.status_code == 401)
    r = client.get("/api/v1/market/symbols", headers={"Authorization": "Bearer not-a-real-token"})
    check("symbols with bad token -> 401", r.status_code == 401)

    token = _get_token()
    H = {"Authorization": f"Bearer {token}"}
    print("\nAuthenticated:")
    r = client.get("/api/v1/market/symbols", headers=H)
    check("list symbols", r.status_code == 200 and len(r.json()) >= 1, f"{len(r.json())} symbols")
    r = client.get("/api/v1/market/ohlcv", params={"symbol": "BTC/USDT", "limit": 10}, headers=H)
    check("get ohlcv", r.status_code == 200 and len(r.json()) == 10)

    r = client.get("/api/v1/market/price", params={"symbol": "BTC/USDT"}, headers=H)
    price_ok = r.status_code == 200 and r.json().get("price", 0) > 0
    check("live price", price_ok, f"${r.json().get('price'):,} ({r.json().get('change_pct_24h')}% 24h)" if price_ok else r.text[:120])
    r = client.get("/api/v1/market/prices", headers=H)
    prices_ok = r.status_code == 200 and len(r.json()) >= 1
    check("batch prices (watchlist)", prices_ok, f"{len(r.json())} coins" if prices_ok else r.text[:120])

    r = client.get("/api/v1/signals/latest", params={"symbol": "BTC/USDT"}, headers=H)
    latest_ok = r.status_code == 200 and len(r.json()) >= 1
    summary = ", ".join(f"{s['rule']}={s['signal']}({s['confidence']})" for s in r.json()) if latest_ok else r.text[:120]
    check("latest signals", latest_ok, summary)
    r = client.get("/api/v1/signals", params={"symbol": "BTC/USDT", "rule": "rsi", "limit": 5}, headers=H)
    check("signal history", r.status_code == 200 and len(r.json()) >= 1, f"{len(r.json())} rows")

    # SL/TP backtest — buy & hold only exits via stop/target, so reasons must appear
    r = client.post("/api/v1/backtests", headers=H,
                    json={"symbol": "BTC/USDT", "timeframe": "1h", "rule": "buy_and_hold",
                          "lookback_days": 60, "sl_pct": 2, "tp_pct": 3})
    sltp_id = r.json().get("id") if r.status_code == 201 else None
    reasons = set()
    if sltp_id:
        reasons = {t["exit_reason"] for t in client.get(f"/api/v1/backtests/{sltp_id}/trades", headers=H).json()}
        client.delete(f"/api/v1/backtests/{sltp_id}", headers=H)
    check("backtest with SL/TP", bool(sltp_id) and bool(reasons & {"stop_loss", "take_profit"}), str(reasons))

    # short + leverage backtest
    r = client.post("/api/v1/backtests", headers=H,
                    json={"symbol": "ETH/USDT", "timeframe": "1d", "rule": "ema_crossover",
                          "direction": "both", "leverage": 3})
    bid = r.json().get("id") if r.status_code == 201 else None
    sides = set()
    if bid:
        sides = {t["side"] for t in client.get(f"/api/v1/backtests/{bid}/trades", headers=H).json()}
        client.delete(f"/api/v1/backtests/{bid}", headers=H)
    check("long/short + leverage backtest", bool(bid) and "sell" in sides, str(sides))

    # optimizer
    r = client.post("/api/v1/backtests/optimize", headers=H,
                    json={"symbol": "BTC/USDT", "timeframe": "1d", "rule": "ema_crossover"})
    opt_ok = r.status_code == 200 and len(r.json().get("results", [])) >= 5
    check("optimizer", opt_ok, f"{len(r.json().get('results', []))} combos" if opt_ok else r.text[:120])

    r = client.post(
        "/api/v1/backtests",
        headers=H,
        json={"symbol": "SOL/USDT", "rule": "macd_crossover"},
    )
    ok = r.status_code == 201 and r.json().get("metrics")
    run_id = r.json().get("id") if ok else None
    check("create backtest", bool(ok), f"id={run_id} ret={r.json().get('metrics',{}).get('total_return_pct') if ok else r.text[:120]}")

    if run_id:
        r = client.get("/api/v1/backtests", headers=H)
        check("list backtests", r.status_code == 200 and any(b["id"] == run_id for b in r.json()))
        r = client.get(f"/api/v1/backtests/{run_id}", headers=H)
        check("get detail + equity", r.status_code == 200 and len(r.json().get("equity_curve", [])) > 0,
              f"{len(r.json().get('equity_curve', []))} equity points")
        r = client.get(f"/api/v1/backtests/{run_id}/trades", headers=H)
        check("get trades", r.status_code == 200, f"{len(r.json())} trades")
        r = client.delete(f"/api/v1/backtests/{run_id}", headers=H)
        gone = client.get(f"/api/v1/backtests/{run_id}", headers=H).status_code == 404
        check("delete backtest", r.status_code == 204 and gone)

    # alerts + scanner
    r = client.get("/api/v1/scanner", headers=H)
    check("scanner", r.status_code == 200 and len(r.json()) >= 1, f"{len(r.json())} coins")
    r = client.post("/api/v1/alerts", headers=H,
                    json={"symbol": "BTC/USDT", "kind": "price", "config": {"op": "above", "value": 1}})
    alert_id = r.json().get("id") if r.status_code == 201 else None
    check("create alert", bool(alert_id))
    r = client.get("/api/v1/alerts", headers=H)
    check("list alerts", r.status_code == 200 and any(a["id"] == alert_id for a in r.json()))
    r = client.get("/api/v1/notifications", headers=H)
    check("list notifications", r.status_code == 200)
    if alert_id:
        r = client.delete(f"/api/v1/alerts/{alert_id}", headers=H)
        check("delete alert", r.status_code == 204)

    r = client.get("/api/v1/trade-plan", params={"symbol": "BTC/USDT", "timeframe": "1h"}, headers=H)
    tp_ok = r.status_code == 200 and "direction" in r.json() and "verdict" in r.json()
    j = r.json()
    check("trade plan (AI)", tp_ok, f"{j.get('direction')}/{j.get('verdict')} conf {j.get('confidence')} ai={j.get('ai_used')}" if tp_ok else r.text[:120])

    # take a leveraged paper trade, then exit it
    r = client.post("/api/v1/positions", headers=H, json={"symbol": "BTC/USDT", "direction": "long", "margin": 200, "leverage": 5})
    pos_ok = r.status_code == 201 and len(r.json()) >= 1
    pid = next((p["id"] for p in r.json() if p["status"] == "open"), None) if pos_ok else None
    check("take trade (5x long)", bool(pid))
    r = client.get("/api/v1/positions", headers=H)
    check("list positions", r.status_code == 200 and any(p["id"] == pid for p in r.json()))
    if pid:
        r = client.post(f"/api/v1/positions/{pid}/close", headers=H)
        closed = next((p for p in r.json() if p["id"] == pid), None)
        check("exit position", r.status_code == 200 and closed and closed["status"] == "closed", f"pnl {closed['pnl'] if closed else '?'}")
        r = client.delete(f"/api/v1/positions/{pid}", headers=H)
        absent = all(p["id"] != pid for p in client.get("/api/v1/positions", headers=H).json())
        check("delete position", r.status_code == 204 and absent)

    # strategies + paper trading
    r = client.post("/api/v1/strategies", headers=H, json={
        "name": "smoke BH", "symbol": "SOL/USDT", "timeframe": "1d",
        "rule": "buy_and_hold", "params": {},
    })
    strat_id = r.json().get("id") if r.status_code == 201 else None
    check("create strategy", bool(strat_id))
    if strat_id:
        r = client.post(f"/api/v1/strategies/{strat_id}/paper/start", headers=H, json={"initial_capital": 5000})
        check("paper start", r.status_code == 200 and r.json().get("initial_capital") == 5000)
        r = client.post(f"/api/v1/strategies/{strat_id}/paper/step", headers=H)
        opened = r.status_code == 200 and (r.json().get("position") is not None)
        check("paper step opens position", opened, f"equity {r.json().get('equity')}")
        r = client.get(f"/api/v1/strategies/{strat_id}/paper", headers=H)
        check("paper status", r.status_code == 200)
        r = client.post(f"/api/v1/strategies/{strat_id}/paper/stop", headers=H)
        check("paper stop", r.status_code == 200 and r.json().get("active") is False)
        r = client.delete(f"/api/v1/strategies/{strat_id}", headers=H)
        check("delete strategy", r.status_code == 204)

    failed = [c for c in checks if not c[1]]
    print(f"\n{'ALL PASSED' if not failed else f'{len(failed)} FAILED'} "
          f"({len(checks)-len(failed)}/{len(checks)})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
