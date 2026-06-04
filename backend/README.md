# Algomer Backend

Python API + worker (TDD §4). Connects to Supabase Postgres directly (the
trusted, RLS-bypassing path) and to Binance's public API for market data.
User auth is delegated to Supabase; the API verifies the caller's access token
and **enforces ownership on every query**.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env   # fill in Supabase URL + keys + DATABASE_URL
```

## Run the API

```bash
uvicorn backend.app.main:app --reload --port 8000
# docs:  http://localhost:8000/docs      (OpenAPI/Swagger)
# health: /healthz (liveness), /readyz (DB reachable)
```

## Endpoints (v1)

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET  | `/api/v1/market/symbols`            | yes | list tracked symbols |
| GET  | `/api/v1/market/ohlcv`              | yes | candles by symbol/timeframe |
| POST | `/api/v1/backtests`                 | yes | run + persist a backtest |
| GET  | `/api/v1/backtests`                 | yes | list own runs |
| GET  | `/api/v1/backtests/{id}`            | yes | run detail + equity curve |
| GET  | `/api/v1/backtests/{id}/trades`     | yes | per-trade ledger |

Auth: send `Authorization: Bearer <supabase-access-token>`. Get a token in the
frontend via the Supabase client (publishable key), or for testing via the
password grant against `/auth/v1/token`.

## Operational scripts

```bash
python -m backend.scripts.apply_migrations        # apply supabase/migrations
python -m backend.scripts.verify_schema           # check tables + RLS
python -m backend.scripts.ingest_ohlcv            # Binance -> ohlcv
python -m backend.scripts.run_backtest --symbol BTC/USDT --rule ema_crossover --fast 9 --slow 21
python -m backend.scripts.smoke_api               # end-to-end API smoke test
```

## Background workers (run on a schedule — see crontab)

```bash
python -m backend.scripts.refresh_market          # keep candles + signals fresh
python -m backend.scripts.generate_signals        # (re)compute signals
python -m backend.scripts.run_scanner             # evaluate alerts -> notifications
python -m backend.scripts.run_paper               # step paper-trading accounts forward
python -m backend.scripts.run_autoexit            # close positions that hit stop/target (all users)
```

Example cron (every few minutes):
```
*/3 * * * * cd <repo> && .venv/bin/python -m backend.scripts.run_scanner
*/5 * * * * cd <repo> && .venv/bin/python -m backend.scripts.refresh_market
*/5 * * * * cd <repo> && .venv/bin/python -m backend.scripts.run_paper
```

## Layout

```
app/
  main.py            FastAPI app + health
  core/
    config.py        settings (rejects legacy Supabase keys)
    db.py            Postgres connection (DATABASE_URL parser)
    supabase.py      secret-key client (for future REST needs)
  api/
    deps.py          auth (verify Supabase token) + db-conn dependencies
    schemas.py       request/response models
    routes_market.py, routes_backtests.py
  services/
    market_data.py   Binance -> Supabase ingestion
    backtest.py      OHLCV -> validated engine -> persisted runs + trades
    auth_admin.py    demo-user provisioning (pre-signup-UI)
scripts/             operational CLIs (above)
```

## Notes

- Backtests run **synchronously** in the request for the MVP. Production would
  enqueue to a worker (Celery, TDD §10) and poll for status.
- The backtest engine is imported from `research/edge_study` — single validated
  source of the return/equity math and the no-lookahead guarantee.
- Live trading is **not** exposed and stays gated off until explicitly approved.
- Target runtime is Python 3.12+; the code also runs on 3.9 (local dev).
