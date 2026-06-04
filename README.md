# Algomer

**AI-Powered Crypto Trading Intelligence**

Algomer collects market data, generates trading signals, backtests strategies,
and (later) executes trades — to replace emotional trading with data-driven
decisions.

> ⚠️ **Status: pre-build / validation.** No production code yet. The current
> priority is to answer the one question the whole product rests on: *do the
> candidate rule-based strategies have a real edge after fees and slippage?*
> See [`research/`](research/).

## Documentation

| Doc | Purpose |
|-----|---------|
| [docs/PRD.md](docs/PRD.md) | Product Requirements — *what* and *why* |
| [docs/FRD.md](docs/FRD.md) | Functional Requirements — *how it behaves* |
| [docs/TDD.md](docs/TDD.md) | Technical Design — *how it's built* |
| [research/README.md](research/README.md) | Edge-validation study (run this first) |
| [supabase/README.md](supabase/README.md) | Database + auth layer (schema, RLS, setup) |

## Stack

**Supabase** (Postgres · Auth · RLS · Realtime) · **Python** backend/worker
(FastAPI; Binance ingest, signals, backtests, paper engine) · **Next.js**
frontend. Uses Supabase's new API keys (`sb_publishable_…` / `sb_secret_…`),
not the legacy `anon` key. Live real-money trading is **not built** and stays
gated off (`ENABLE_LIVE_TRADING=false`) until explicitly approved.

## Layout

```
docs/        PRD · FRD · TDD
research/    edge-validation study (the decision gate)
supabase/    migrations (schema + RLS) — the data/auth layer
backend/     Python API + worker (FastAPI, ingestion, backtest service)
frontend/    Next.js app (Supabase auth, dashboard, backtest UI)
```

## Run the full stack locally

```bash
# 1. backend API — from the repo root, with the virtualenv ACTIVE
source .venv/bin/activate                              # uvicorn lives in here
uvicorn backend.app.main:app --reload --port 8000      # http://localhost:8000/docs
# (no venv? one-off: .venv/bin/uvicorn backend.app.main:app --reload --port 8000)

# 2. frontend (separate terminal)
cd frontend && npm install && npm run dev              # http://localhost:8888
```

Sign up / log in, pick a symbol + strategy, run a backtest, and view the equity
curve and trade ledger. The frontend authenticates with Supabase and calls the
backend with the user's access token.

## Quick start — run the edge study

The research spike is self-contained (only `pandas`, `numpy`, `requests`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r research/requirements.txt
python -m research.run_edge_study
```

It fetches real OHLCV from Binance's public API, runs each candidate strategy
against a buy-and-hold baseline with realistic fees + slippage, and prints a
comparison report. **Read the result before writing any product code** — if no
strategy beats buy-and-hold after costs, the strategy set needs rethinking, not
the platform.

## Build order (TDD §16)

1. Data layer (OHLCV ingest + TimescaleDB)
2. **Backtester + edge validation ← decision gate (we are here)**
3. Signal engine + strategies API
4. Paper trading
5. Auth + dashboard + frontend
6. Phase 2: live execution, AI prediction, sentiment

## Product Owner

Abdul Vajid
