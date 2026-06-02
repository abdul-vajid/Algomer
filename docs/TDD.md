# Technical Design Document (TDD)

## Product Name
Algomer — AI-Powered Crypto Trading Intelligence

## Document Status
TDD v1.0 — derived from [PRD v1.0](PRD.md) and [FRD v1.0](FRD.md)

## Product Owner
Abdul Vajid

---

# 1. Purpose & Scope

This document describes *how Algomer is built*: architecture, components, data
model, APIs, the data + backtest pipelines, security, and deployment.

Scope is **Phase 1 / MVP** (PRD §11): Binance, OHLCV, indicators, signal engine,
backtesting, paper trading, dashboard. Phase 2+ components (ML prediction,
sentiment, multi-exchange, live trading) are described at an interface level so
the MVP design does not paint us into a corner, but are not implemented now.

Design principle: **right-size for the actual near-term target (≈100 users,
PRD §4)**, while keeping clean seams so the PRD's 10k-user NFR is reachable
without a rewrite. We do not build for 10k users on day one.

---

# 2. Architecture Overview

```
                         ┌──────────────────────────┐
                         │        Web Client         │
                         │  Next.js + TS + Tailwind  │
                         └─────────────┬─────────────┘
                                       │ HTTPS / JSON (REST)
                                       ▼
                         ┌──────────────────────────┐
                         │      API Service          │
                         │   FastAPI (Python)        │
                         │  auth · strategies · data │
                         │  backtests · dashboard    │
                         └───┬──────────┬────────┬───┘
                             │          │        │
              ┌──────────────┘          │        └───────────────┐
              ▼                         ▼                        ▼
    ┌───────────────────┐   ┌────────────────────┐   ┌────────────────────┐
    │  PostgreSQL +      │   │       Redis         │   │   Celery Workers    │
    │  TimescaleDB       │   │  broker · cache ·   │◄──┤  data-ingest        │
    │  (relational +     │   │  rate-limit         │   │  signal-gen         │
    │   time-series)     │   └────────────────────┘   │  backtest-runner    │
    └─────────▲──────────┘                             │  paper-engine       │
              │                                        └─────────┬──────────┘
              │                                                  │
              │                                                  ▼
              │                                       ┌────────────────────┐
              └───────────────────────────────────────┤  Binance API        │
                                                       │  (REST + websocket) │
                                                       └────────────────────┘
```

- **API Service** is stateless (horizontally scalable behind a load balancer).
- **Celery workers** do all long-running and scheduled work; the API never
  blocks on ingestion, signal generation, or backtests.
- **Redis** is broker (Celery), cache (dashboard/query), and rate-limiter store.
- **Postgres + TimescaleDB** is the single source of truth; OHLCV lives in a
  TimescaleDB hypertable.

---

# 3. Technology Stack (per PRD §10)

| Layer          | Choice                                   |
|----------------|------------------------------------------|
| Frontend       | Next.js, TypeScript, Tailwind CSS        |
| Backend API    | FastAPI (Python 3.12+), Pydantic v2      |
| ORM/Migrations | SQLAlchemy 2.x + Alembic                 |
| Database       | PostgreSQL 16 + TimescaleDB extension    |
| Queue/Cache    | Redis 7, Celery 5                        |
| Exchange       | `ccxt` (Binance) + native websocket      |
| Indicators     | `pandas` + `pandas-ta` (or `ta-lib`)     |
| AI (Phase 2)   | scikit-learn, XGBoost, PyTorch           |
| Container      | Docker                                   |
| Hosting        | AWS ECS (Fargate)                        |
| Monitoring     | CloudWatch + structured JSON logs        |

---

# 4. Service Components

| Component        | Responsibility | Implements (FRD) |
|------------------|----------------|------------------|
| `api`            | HTTP API, auth, request validation, orchestration | AUTH, STR, DASH read paths |
| `data-ingest`    | Backfill + streaming OHLCV from Binance, gap detection | MKT |
| `indicators`     | Compute indicators from OHLCV | FR-MKT-007 |
| `signal-gen`     | Evaluate rules per closed candle, persist signals | SIG |
| `backtest-runner`| Run reproducible backtests, emit ledger + metrics | BT |
| `paper-engine`   | Simulate fills on live data, maintain virtual portfolio | PT |
| `exec-engine`    | (Phase 2) Place + reconcile live orders | LT |
| `notifier`       | (Phase 2) Email/Telegram alerts | — |

In MVP these run as Celery task families within shared worker images, separated
by queue name, not as distinct deployables (simpler ops at this scale).

---

# 5. Data Model

PostgreSQL for relational entities; TimescaleDB hypertable for OHLCV.
All money/quantity columns use `NUMERIC` (fixed precision) per FR-X-002.
All timestamps are `TIMESTAMPTZ` stored in UTC (FR-X-003).

## 5.1 Relational schema (Postgres)

```sql
-- users & auth ----------------------------------------------------------
users (
  id              UUID PK,
  email           CITEXT UNIQUE NOT NULL,
  password_hash   TEXT,                    -- argon2; null if OAuth-only
  role            TEXT NOT NULL DEFAULT 'user',  -- 'user' | 'admin'
  email_verified  BOOLEAN NOT NULL DEFAULT false,
  mfa_secret_enc  BYTEA,                   -- phase 2
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
)

auth_tokens (              -- email verify / password reset / refresh
  id            UUID PK,
  user_id       UUID FK -> users,
  kind          TEXT NOT NULL,            -- 'verify'|'reset'|'refresh'
  token_hash    TEXT NOT NULL,
  expires_at    TIMESTAMPTZ NOT NULL,
  consumed_at   TIMESTAMPTZ
)

-- exchange connectivity (phase 2 live) ---------------------------------
exchange_accounts (
  id            UUID PK,
  user_id       UUID FK -> users,
  exchange      TEXT NOT NULL DEFAULT 'binance',
  api_key_enc   BYTEA NOT NULL,           -- envelope-encrypted (TDD §9)
  api_secret_enc BYTEA NOT NULL,
  label         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, exchange, label)
)

-- instruments ----------------------------------------------------------
symbols (
  id            SERIAL PK,
  canonical     TEXT UNIQUE NOT NULL,      -- 'BTC/USDT'
  exchange_sym  TEXT NOT NULL,             -- 'BTCUSDT'
  base          TEXT NOT NULL,
  quote         TEXT NOT NULL,
  active        BOOLEAN NOT NULL DEFAULT true
)

-- strategies -----------------------------------------------------------
strategies (
  id            UUID PK,
  user_id       UUID FK -> users,
  name          TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT 'draft',  -- draft|backtested|paper|live|disabled
  mode          TEXT NOT NULL DEFAULT 'backtest',-- backtest|paper|live  (FR-STR-003)
  config        JSONB NOT NULL,            -- rules, params, sizing, SL/TP, symbols, timeframe
  version       INT NOT NULL DEFAULT 1,    -- bumped on edit (FR-STR-004)
  enabled       BOOLEAN NOT NULL DEFAULT false,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)

strategy_versions (        -- immutable history (FR-STR-004)
  id            UUID PK,
  strategy_id   UUID FK -> strategies,
  version       INT NOT NULL,
  config        JSONB NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (strategy_id, version)
)

-- signals --------------------------------------------------------------
signals (
  id            BIGSERIAL PK,
  symbol_id     INT FK -> symbols,
  timeframe     TEXT NOT NULL,
  rule          TEXT NOT NULL,
  params        JSONB NOT NULL,
  signal        TEXT NOT NULL,             -- BUY|SELL|HOLD  (FR-SIG-003)
  confidence    SMALLINT NOT NULL,         -- 0-100          (FR-SIG-004)
  candle_close  TIMESTAMPTZ NOT NULL,      -- the closed candle it derives from
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (symbol_id, timeframe, rule, candle_close)  -- idempotent (FR-SIG-005)
)

-- backtests ------------------------------------------------------------
backtest_runs (
  id            UUID PK,
  strategy_id   UUID FK -> strategies,
  strategy_version INT NOT NULL,
  config_snapshot JSONB NOT NULL,          -- full inputs (reproducibility FR-BT-008)
  range_start   TIMESTAMPTZ NOT NULL,
  range_end     TIMESTAMPTZ NOT NULL,
  start_capital NUMERIC NOT NULL,
  fee_bps       NUMERIC NOT NULL,
  slippage_bps  NUMERIC NOT NULL,
  status        TEXT NOT NULL,             -- queued|running|done|failed
  metrics       JSONB,                     -- net_profit, win_rate, sharpe, max_dd, profit_factor...
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at  TIMESTAMPTZ
)

-- unified trade ledger (paper + backtest + live) -----------------------
trades (
  id            BIGSERIAL PK,
  account_kind  TEXT NOT NULL,             -- 'backtest'|'paper'|'live'
  source_id     UUID,                      -- backtest_run.id or paper_account.id
  user_id       UUID FK -> users,
  strategy_id   UUID FK -> strategies,
  symbol_id     INT FK -> symbols,
  side          TEXT NOT NULL,             -- buy|sell
  entry_time    TIMESTAMPTZ NOT NULL,
  entry_price   NUMERIC NOT NULL,
  exit_time     TIMESTAMPTZ,
  exit_price    NUMERIC,
  qty           NUMERIC NOT NULL,
  fees          NUMERIC NOT NULL DEFAULT 0,
  pnl           NUMERIC,                   -- realized; null while open
  exit_reason   TEXT                       -- signal|stop_loss|take_profit|manual
)

paper_accounts (
  id            UUID PK,
  user_id       UUID FK -> users,
  strategy_id   UUID FK -> strategies,
  base_currency TEXT NOT NULL DEFAULT 'USDT',
  cash          NUMERIC NOT NULL,
  equity        NUMERIC NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)

-- audit ----------------------------------------------------------------
audit_log (                -- append-only (FR-X-001)
  id            BIGSERIAL PK,
  user_id       UUID,
  actor_role    TEXT,
  action        TEXT NOT NULL,             -- login|connect_key|enable_live|kill|role_change...
  target        TEXT,
  ip            INET,
  metadata      JSONB,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
```

## 5.2 Time-series schema (TimescaleDB hypertable)

```sql
ohlcv (
  symbol_id   INT NOT NULL,
  timeframe   TEXT NOT NULL,             -- '1m','5m','15m','1h','4h','1d'
  open_time   TIMESTAMPTZ NOT NULL,
  open        NUMERIC NOT NULL,
  high        NUMERIC NOT NULL,
  low         NUMERIC NOT NULL,
  close       NUMERIC NOT NULL,
  volume      NUMERIC NOT NULL,
  PRIMARY KEY (symbol_id, timeframe, open_time)   -- upsert key (FR-MKT-004)
);
SELECT create_hypertable('ohlcv', 'open_time', chunk_time_interval => INTERVAL '7 days');
-- compression policy on chunks older than 30 days; retention configurable per FR-MKT-002.
```

Indicators (FR-MKT-007) are computed on demand from OHLCV (cached in Redis for
hot ranges) rather than materialized in MVP — avoids storage blow-up and keeps
a single source of truth. A continuous aggregate (TimescaleDB) MAY be added for
higher timeframes if query latency demands it.

---

# 6. API Design (REST)

Base path `/api/v1`. JSON. JWT bearer auth except where noted. OpenAPI schema
auto-generated by FastAPI.

```
POST   /auth/register                 (public)
POST   /auth/login                    (public) -> {access, refresh}
POST   /auth/refresh                  (public)
POST   /auth/verify-email             (public, token)
POST   /auth/password-reset/request   (public)
POST   /auth/password-reset/confirm   (public, token)
POST   /auth/logout-all

GET    /symbols
GET    /market/ohlcv?symbol&timeframe&start&end&limit   (FR-MKT-006)
GET    /market/indicators?symbol&timeframe&name&...     (FR-MKT-007)

GET    /strategies
POST   /strategies                    (FR-STR-001)
GET    /strategies/{id}
PATCH  /strategies/{id}               (bumps version, FR-STR-004)
POST   /strategies/{id}/enable
POST   /strategies/{id}/disable
POST   /strategies/{id}/mode          (backtest|paper|live; live gated FR-STR-005)

POST   /backtests                     (enqueue; returns run id)   (FR-BT-001)
GET    /backtests/{id}                (status + metrics)          (FR-BT-002)
GET    /backtests/{id}/trades         (per-trade ledger)          (FR-BT-006)
GET    /backtests/{id}/equity         (equity curve)

POST   /paper/{strategyId}/start      (FR-PT-001)
POST   /paper/{strategyId}/stop
GET    /paper/{strategyId}/portfolio  (FR-PT-003)
GET    /paper/{strategyId}/trades     (FR-PT-004)

GET    /dashboard/summary             (FR-DASH-001)
GET    /dashboard/positions           (FR-DASH-004)
GET    /dashboard/equity

# Phase 2
POST   /exchange/connect              (FR-LT-001)
POST   /strategies/{id}/kill          (FR-LT-004; admin + owner)
GET    /predictions?symbol&timeframe  (PRED)
GET    /insights/sentiment            (INS)
```

Conventions: cursor pagination on list/series endpoints; idempotency key
header on `POST /backtests` and any order placement; all errors return a
structured `{code, message}` with no internals leaked (FR-X-004).

---

# 7. Market Data Pipeline (MKT)

**Backfill (FR-MKT-002):** a Celery task pages historical klines via `ccxt`
respecting Binance rate limits, upserts into `ohlcv`. Chunked by time window;
resumable via a per-(symbol,timeframe) watermark.

**Streaming (FR-MKT-003):** a long-lived websocket subscriber per symbol set
receives kline updates; only **closed** candles are persisted to `ohlcv`
(in-progress candles cached in Redis for live display). REST poll fallback runs
every timeframe interval to catch missed messages.

**Gap detection (FR-MKT-005):** a periodic task scans each (symbol,timeframe)
for missing `open_time` slots within the expected cadence and enqueues targeted
backfill.

**Rate-limit safety:** all exchange calls go through a Redis token-bucket
limiter; on `429`/ban the pipeline backs off exponentially and never crashes
the worker.

---

# 8. Signal & Backtest Engines

## 8.1 Signal engine (SIG)

Each rule is a pure function `f(candles_df, params) -> (signal, confidence)`
evaluated on the **closed** candle (FR-SIG-005). Rules registered in a registry
keyed by name so strategies reference them declaratively in `config`. Composite
strategies aggregate per FR-SIG-007 (majority / unanimous / weighted).
Generation runs as a Celery task triggered on each candle close; results upsert
into `signals` (unique key guarantees idempotency).

## 8.2 Backtest engine (BT) — correctness is the design goal

A single **event-driven simulator** is shared by backtest and paper engines so
their fills are identical (FR-PT-002):

1. Iterate candles in ascending time.
2. At candle *t* close, evaluate the strategy using only data ≤ *t*
   (**no lookahead**, FR-BT-005).
3. Orders generated at *t* fill at *t+1* open, adjusted by **slippage**
   (FR-BT-004) and charged **fees** (FR-BT-003).
4. On each candle, check open positions against stop-loss / take-profit.
5. Append fills to the ledger; track cash + equity each step (FR-BT-006).

Outputs: `trades` rows (`account_kind='backtest'`), an equity-curve series, and
computed metrics — Net Profit, Win Rate, Sharpe (annualized from per-period
returns), Max Drawdown, Profit Factor, trade count, avg duration (FR-BT-002).

**Reproducibility (FR-BT-008):** the run stores a full `config_snapshot` and
pins the strategy version + data range; no RNG, or seeded if introduced.
A lookahead-detection test (FR-BT-005 acceptance) is part of CI.
Walk-forward (FR-BT-007) splits the range into train/validation windows and
reports metrics separately. Low-trade-count runs are flagged (FR-BT-010).

---

# 9. Security Design (PRD §9, FRD §15)

- **Passwords:** Argon2id hashing. No plaintext, ever.
- **JWT:** short-lived access token (≤30m) + rotating refresh token; refresh
  tokens stored hashed in `auth_tokens`, revocable (FR-AUTH-009).
- **Exchange API keys (FR-LT-001/006):** envelope encryption. A per-record data
  key encrypts the secret; the data key is wrapped by **AWS KMS**. Plaintext
  secrets exist only in worker memory at order time, are never logged, and are
  excluded from all serializers. Keys stored as `BYTEA` (`*_enc` columns).
- **RBAC (FR-AUTH-010):** role checked in a FastAPI dependency on every
  protected route; admin-only routes (audit, kill switch) double-gated.
- **Audit log (FR-X-001):** append-only table; no `UPDATE`/`DELETE` grant for
  the app role; security events written synchronously.
- **Transport:** TLS everywhere; secrets via environment / AWS Secrets Manager,
  never committed.
- **Rate limiting:** per-IP and per-user limits on auth and write endpoints
  (Redis), mitigating brute force (complements FR-AUTH-008).
- **Kill switch (FR-LT-004):** flips a per-strategy + global flag in Redis that
  the exec-engine checks before every order; defaults to "trading off" on any
  ambiguity.

---

# 10. Background Jobs (Celery)

| Queue        | Task                         | Trigger             |
|--------------|------------------------------|---------------------|
| `ingest`     | backfill_range               | on-demand / gap     |
| `ingest`     | poll_recent                  | beat, per timeframe |
| `signals`    | generate_signals             | on candle close     |
| `backtest`   | run_backtest                 | API enqueue         |
| `paper`      | step_paper_accounts          | beat / candle close |
| `maint`      | detect_gaps, compress_chunks | beat (periodic)     |

Celery Beat schedules periodic tasks. Workers are idempotent and safe to retry.
Backtests run on a dedicated queue so heavy CPU work never starves ingestion.

---

# 11. Frontend (Next.js)

- App Router, server components for data-heavy reads, client components for
  interactive charts.
- Auth via httpOnly cookie holding the refresh token; access token in memory.
- Charts: lightweight candlestick lib (e.g. TradingView Lightweight Charts) for
  OHLCV + equity curve (FR-DASH-007).
- Dashboard summary endpoint is cached (Redis, short TTL) to hit the < 2s budget
  (FR-DASH-003).
- A persistent risk-disclaimer banner (FR-X-005).

---

# 12. Deployment & Infrastructure (PRD §10)

- **Containers:** separate images for `api`, `worker`, `frontend`.
- **AWS ECS Fargate:** `api` service (autoscaled on CPU/latency), `worker`
  service(s) per queue, `frontend` service. ALB in front of `api` + `frontend`.
- **Data:** Amazon RDS for PostgreSQL with the TimescaleDB extension (or
  self-managed Timescale on EC2 if RDS extension support is insufficient —
  **[OPEN]** verify TimescaleDB availability on RDS for the target features),
  ElastiCache (Redis).
- **Secrets:** AWS Secrets Manager + KMS (see §9).
- **CI/CD:** build → test (incl. lookahead test) → migrate (Alembic) → deploy.
- **Migrations:** Alembic, run as a one-off task before service rollout.

---

# 13. Observability (PRD §9, §10)

- Structured JSON logs → CloudWatch; correlation IDs per request and per task.
- Metrics: ingestion lag, websocket health, signal-gen latency (must show
  < 1s, FR-SIG-008), backtest duration, API p95 latency, queue depths.
- Alarms: data staleness, worker death, queue backlog, error-rate spikes.
- Health endpoints: `/healthz` (liveness), `/readyz` (DB + Redis reachable).

---

# 14. Non-Functional Targets — pragmatic stance

The PRD's NFRs (99.9% uptime, 10k concurrent, 1s signal, 2s dashboard) are the
*aspiration*. For the MVP target of ≈100 users we engineer to:

| NFR             | PRD target      | MVP engineering target | Path to PRD target |
|-----------------|-----------------|------------------------|--------------------|
| Signal latency  | < 1s            | < 1s (already)         | per-rule vectorization |
| Dashboard load  | < 2s            | < 2s with Redis cache  | same |
| Uptime          | 99.9%           | best-effort single-AZ  | multi-AZ RDS + 2+ api tasks |
| Concurrency     | 10k             | ~hundreds              | stateless api autoscale; read replicas; partition ohlcv |

The architecture (stateless API, queue-based workers, TimescaleDB) reaches the
PRD numbers by scaling out, not rewriting — so we defer that cost.

---

# 15. Risks & Mitigations

| Risk | Mitigation |
|------|-----------|
| Strategies show no real edge | Build backtester first; prove edge with honest fees/slippage before investing in UI/live. |
| Backtest over-optimism (lookahead/overfit) | Lookahead CI test, walk-forward, low-trade-count warnings. |
| Exchange API key compromise | KMS envelope encryption, no logging, least-privilege keys, kill switch. |
| Regulatory exposure on auto-execution | Gate live behind verification + tested strategy; resolve legal posture before FR-LT ships (FRD §17). |
| Rate limits / exchange outages | Token-bucket limiter, backoff, stale-data banners. |
| Float rounding in money math | NUMERIC everywhere (FR-X-002). |

---

# 16. Recommended Build Order

1. **Data layer:** symbols + `ohlcv` hypertable, backfill + streaming ingest (MKT).
2. **Backtester:** event-driven simulator + metrics + lookahead test (BT).
   *Decision gate: do candidate strategies show edge after fees/slippage?*
3. **Signal engine** (SIG) and **strategies** (STR) APIs.
4. **Paper engine** (PT) reusing the simulator.
5. **Auth** (AUTH) + **dashboard** (DASH) + frontend.
6. **Phase 2:** live execution (LT), AI prediction (PRED), sentiment (INS).

This front-loads the question that decides whether the product is viable
(step 2) before building everything that depends on the answer.

---

# 17. Open Items

1. TimescaleDB on RDS feature parity — verify before committing to RDS (§12).
2. Spot-only vs. derivatives in Phase 1 (FRD §17 assumption) — confirms funding
   rate / OI ingestion priority.
3. Billing/subscription system — not yet designed (PRD §4 revenue goal).
4. Legal review for key custody + auto-execution before any live trading.
