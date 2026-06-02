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

## Planned stack (per PRD §10 / TDD §3)

Next.js · FastAPI · PostgreSQL + TimescaleDB · Redis + Celery · Docker / AWS ECS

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
