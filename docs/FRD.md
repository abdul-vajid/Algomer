# Functional Requirements Document (FRD)

## Product Name
Algomer — AI-Powered Crypto Trading Intelligence

## Document Status
FRD v1.0 — derived from [PRD v1.0](PRD.md)

## Product Owner
Abdul Vajid

---

# 1. Purpose & Scope

This document translates the [PRD](PRD.md) into precise, testable functional
requirements: the exact behaviors, inputs, outputs, validation rules, and edge
cases the system must implement.

- The **PRD** answers *what* and *why*.
- This **FRD** answers *how the system behaves*.
- The **[TDD](TDD.md)** answers *how it is built*.

Where the PRD is ambiguous, this document makes an explicit decision and marks
it as an **[ASSUMPTION]** so it can be confirmed.

---

# 2. Conventions

## 2.1 Requirement IDs

Each requirement has a stable ID: `FR-<MODULE>-<NNN>`.

Modules:

| Code   | Module                |
|--------|-----------------------|
| AUTH   | Authentication        |
| MKT    | Market Data           |
| SIG    | Signal Engine         |
| BT     | Backtesting           |
| PT     | Paper Trading         |
| LT     | Live Trading          |
| DASH   | Portfolio Dashboard   |
| PRED   | AI Prediction Engine  |
| INS    | AI Market Insights    |

## 2.2 Priority (MoSCoW + Phase)

- **M** — Must (MVP / Phase 1)
- **S** — Should (Phase 1 if time allows)
- **C** — Could (Phase 2+)
- **W** — Won't (this release; tracked for roadmap)

The PRD's MVP scope (PRD §11) is authoritative: Binance + OHLCV + indicators +
signal engine + backtesting + paper trading + dashboard. AI prediction and
social sentiment are explicitly **Phase 2** and carry priority **C**.

## 2.3 Keyword usage

"MUST", "MUST NOT", "SHOULD", "MAY" follow RFC 2119.

---

# 3. Actors & Roles

| Actor          | Description                                                        |
|----------------|--------------------------------------------------------------------|
| Guest          | Unauthenticated visitor. Can view marketing/landing only.          |
| User           | Registered, authenticated trader. Default role.                    |
| Admin          | Internal operator. Manages users, views audit logs, kills strategies.|
| System         | Automated background workers (data collection, signal generation, execution). |

Role-based access control (RBAC) is required per PRD §9. MVP roles are `User`
and `Admin`. Quant-tier API access (PRD §5) is **Phase 2**.

---

# 4. Authentication & Account Module (AUTH)

| ID          | Pri | Requirement |
|-------------|-----|-------------|
| FR-AUTH-001 | M   | The system MUST allow registration with email + password. Password MUST be ≥10 chars with at least one letter and one digit. |
| FR-AUTH-002 | M   | On registration the system MUST send a verification email containing a single-use token valid for 24 hours. |
| FR-AUTH-003 | M   | An unverified account MUST be able to log in but MUST NOT be able to connect an exchange or enable any trading (paper or live). |
| FR-AUTH-004 | M   | The system MUST support email + password login returning a JWT access token (short-lived, ≤30 min) and a refresh token (≤30 days). |
| FR-AUTH-005 | S   | The system SHOULD support Google OAuth login (PRD §8). |
| FR-AUTH-006 | C   | The system COULD support MFA via TOTP (PRD §8). When enabled, login MUST require a valid 6-digit code. |
| FR-AUTH-007 | M   | The system MUST support password reset via emailed single-use token valid for 1 hour. |
| FR-AUTH-008 | M   | The system MUST lock an account for 15 minutes after 5 consecutive failed logins (brute-force protection). |
| FR-AUTH-009 | M   | The system MUST allow a user to revoke all active sessions (logout everywhere). |
| FR-AUTH-010 | M   | All authenticated actions MUST be authorized against the caller's role (RBAC). |

**Acceptance (FR-AUTH-002/003):** A newly registered user who has not clicked
the verification link sees the dashboard in read-only state; the "Connect
Exchange" and "Enable Trading" controls are disabled with an explanatory tooltip.

---

# 5. Market Data Module (MKT)

Phase 1 = **Binance only**, **OHLCV** primary. Other sources/types are Phase 2+.

| ID         | Pri | Requirement |
|------------|-----|-------------|
| FR-MKT-001 | M   | The system MUST ingest OHLCV candles from Binance for a configured symbol list across timeframes 1m, 5m, 15m, 1h, 4h, 1d. |
| FR-MKT-002 | M   | The system MUST backfill historical OHLCV for each tracked symbol/timeframe to a configurable lookback (default 2 years, or earliest available). |
| FR-MKT-003 | M   | The system MUST keep recent candles current via streaming (websocket) with REST polling as fallback. Live candle lag MUST be < 5s under normal conditions. |
| FR-MKT-004 | M   | OHLCV storage MUST be idempotent: re-ingesting an existing `(symbol, timeframe, open_time)` MUST upsert, never duplicate. |
| FR-MKT-005 | M   | The system MUST detect and log gaps in candle sequences and trigger automatic backfill of missing ranges. |
| FR-MKT-006 | M   | The system MUST expose an API to query OHLCV by symbol, timeframe, and time range, returning candles in ascending time order, paginated. |
| FR-MKT-007 | M   | The system MUST compute and store/derive standard indicators: SMA, EMA, RSI, MACD (line/signal/hist), Bollinger Bands, ATR, and rolling volume. |
| FR-MKT-008 | S   | The system SHOULD normalize symbols to a canonical form (e.g., `BTC/USDT`) decoupled from exchange-specific notation. |
| FR-MKT-009 | C   | The system COULD ingest order book, funding rate, open interest, and liquidations (PRD §6 F1). Phase 2. |
| FR-MKT-010 | C   | The system COULD ingest from Bybit and Coinbase (PRD §6 F1). Phase 2. |

**Edge cases:** exchange rate limits (must back off, never hard-fail the
pipeline), exchange downtime (mark data stale, surface a banner), delisted
symbols (stop ingestion, retain history), timezone/UTC consistency (all
timestamps stored UTC).

---

# 6. Signal Engine Module (SIG)

Rule-based deterministic signals (PRD §6 F2). No ML in Phase 1.

| ID         | Pri | Requirement |
|------------|-----|-------------|
| FR-SIG-001 | M   | The system MUST support these built-in rules: RSI Oversold, RSI Overbought, EMA Crossover, MACD Crossover, Volume Breakout. |
| FR-SIG-002 | M   | Each rule MUST be parameterizable (e.g., RSI period, oversold/overbought thresholds, fast/slow EMA periods). |
| FR-SIG-003 | M   | A signal evaluation MUST output one of `BUY`, `SELL`, `HOLD`. |
| FR-SIG-004 | M   | Each signal MUST carry a confidence score 0–100 (integer). The scoring method MUST be documented and deterministic for a given input. |
| FR-SIG-005 | M   | Signals MUST be generated per closed candle (never on a still-forming candle) to avoid repainting. |
| FR-SIG-006 | M   | The system MUST persist generated signals with: symbol, timeframe, rule, params, signal, confidence, the candle close time it was based on, and generation time. |
| FR-SIG-007 | S   | A user SHOULD be able to compose multiple rules into a strategy with an aggregation policy (e.g., majority vote, all-must-agree, weighted). |
| FR-SIG-008 | M   | Signal generation for a single symbol/timeframe/rule MUST complete in < 1s (PRD §9 performance). |
| FR-SIG-009 | C   | Confidence scoring COULD incorporate AI prediction output once PRED is available. Phase 2. |

**Acceptance (FR-SIG-005):** Given a candle still in progress, no signal row is
written for that candle until its close time has passed.

---

# 7. Strategy Module (cross-cutting)

A **Strategy** is the central user-owned object that binds rules, a symbol set,
risk parameters, and an execution mode (backtest / paper / live).

| ID          | Pri | Requirement |
|-------------|-----|-------------|
| FR-STR-001  | M   | A user MUST be able to create a strategy with: name, symbol(s), timeframe, one or more signal rules + params, position sizing, stop-loss %, take-profit %. |
| FR-STR-002  | M   | A user MUST be able to enable/disable a strategy (PRD §8 Trading). A disabled strategy generates no orders. |
| FR-STR-003  | M   | A strategy MUST have exactly one active execution mode at a time: `backtest`, `paper`, or `live`. |
| FR-STR-004  | M   | Strategy edits MUST be versioned; changing parameters MUST NOT silently rewrite history of past trades/signals. |
| FR-STR-005  | M   | A user MUST NOT be able to set a strategy to `live` unless: email verified, exchange connected, and the strategy has at least one completed backtest. |
| FR-STR-006  | S   | A strategy SHOULD enforce a max concurrent open positions limit and a max capital allocation. |

**FR-STR-005 rationale:** prevents users going live on untested strategies —
directly mitigates the "AI told me to buy and I lost money" liability risk.

---

# 8. Backtesting Module (BT)

This is the make-or-break module. Honesty of the backtest is a functional
requirement, not an implementation detail.

| ID        | Pri | Requirement |
|-----------|-----|-------------|
| FR-BT-001 | M   | A user MUST be able to run a backtest of a strategy over a chosen historical date range and starting capital. |
| FR-BT-002 | M   | The backtest MUST report: Net Profit (abs & %), Win Rate, Sharpe Ratio, Max Drawdown, Profit Factor (PRD §6 F4), plus total trades and average trade duration. |
| FR-BT-003 | M   | The engine MUST apply configurable trading fees (default: taker fee, e.g. 0.1%) to every simulated fill. |
| FR-BT-004 | M   | The engine MUST apply slippage to fills (configurable model; default: fixed bps on market orders). |
| FR-BT-005 | M   | The engine MUST be free of lookahead bias: a decision at candle *t* MUST only use data available at *t*'s close, and fills occur at *t+1* open (or intrabar per documented model). |
| FR-BT-006 | M   | The engine MUST produce a per-trade ledger (entry/exit time, price, size, fees, P&L) and an equity curve time series. |
| FR-BT-007 | S   | The system SHOULD support out-of-sample / walk-forward evaluation (train window vs. validation window) and report metrics separately. |
| FR-BT-008 | M   | Backtest runs MUST be reproducible: same strategy version + same data + same params ⇒ identical results. |
| FR-BT-009 | M   | The system MUST persist each backtest run with its full config and results for later comparison. |
| FR-BT-010 | S   | The system SHOULD warn the user when results rely on too few trades to be statistically meaningful (e.g., < 30 trades). |

**Acceptance (FR-BT-005):** A test harness feeding a known synthetic series
where any lookahead would produce an impossible profit MUST show the engine
declining to "see the future."

---

# 9. Paper Trading Module (PT)

| ID        | Pri | Requirement |
|-----------|-----|-------------|
| FR-PT-001 | M   | A user MUST be able to run a strategy in paper mode against live market data with a virtual balance (default configurable, e.g. 10,000 USDT). |
| FR-PT-002 | M   | Paper fills MUST use the same fee + slippage model as the backtester for consistency. |
| FR-PT-003 | M   | The system MUST maintain a simulated portfolio: cash, open positions, realized & unrealized P&L. |
| FR-PT-004 | M   | The system MUST record full paper trade history (PRD §6 F5). |
| FR-PT-005 | M   | Paper trading MUST honor the strategy's stop-loss and take-profit. |
| FR-PT-006 | M   | Paper P&L MUST update on each new closed candle / price tick for open positions. |

---

# 10. Live Trading Module (LT) — Phase 2 (per PRD §11 exclusions)

Specified now for completeness; priority **C** in MVP.

| ID        | Pri | Requirement |
|-----------|-----|-------------|
| FR-LT-001 | C   | A user MUST connect a Binance API key (trade-enabled) before live trading. Keys MUST be stored encrypted (see [TDD](TDD.md) §9). |
| FR-LT-002 | C   | The system MUST place orders on the connected exchange with position sizing, stop-loss, take-profit, and trailing stop (PRD §6 F6). |
| FR-LT-003 | C   | Every live order MUST be reconciled against the exchange's reported fill; the local ledger MUST reflect actual fills, not intended ones. |
| FR-LT-004 | M   | A global and per-strategy **kill switch** MUST immediately disable order placement. (This is **M** even though live is Phase 2 — it must exist before any real money flows.) |
| FR-LT-005 | C   | The system MUST enforce per-user risk limits (max daily loss, max position size) and auto-disable a strategy that breaches them. |
| FR-LT-006 | C   | The system MUST never log or transmit raw API secrets after storage. |
| FR-LT-007 | C   | Order placement failures (insufficient balance, rejected, rate-limited) MUST be surfaced to the user and recorded, never silently dropped. |

---

# 11. Portfolio Dashboard Module (DASH)

| ID          | Pri | Requirement |
|-------------|-----|-------------|
| FR-DASH-001 | M   | The dashboard MUST show: Current Balance, Open Positions, Daily Profit, Monthly Profit, Risk Exposure (PRD §6 F7). |
| FR-DASH-002 | M   | Each widget MUST clearly indicate whether it reflects paper or live data. |
| FR-DASH-003 | M   | The dashboard MUST render initial view in < 2s (PRD §9). |
| FR-DASH-004 | M   | Open Positions MUST show symbol, side, size, entry price, current price, unrealized P&L. |
| FR-DASH-005 | M   | Daily/Monthly Profit MUST be computed from the trade ledger over the relevant period in the user's timezone. |
| FR-DASH-006 | S   | Risk Exposure SHOULD show % of capital deployed and largest single-position concentration. |
| FR-DASH-007 | S   | The dashboard SHOULD show an equity curve chart for the selected strategy/account. |

**Metric definitions** (to remove ambiguity):

- *Daily Profit* = realized P&L of trades closed today + change in unrealized P&L of open positions since 00:00 user-local.
- *Risk Exposure* = (sum of absolute position notionals) / (total account equity).

---

# 12. AI Prediction Engine (PRED) — Phase 2

| ID          | Pri | Requirement |
|-------------|-----|-------------|
| FR-PRED-001 | C   | The system COULD output a directional prediction `Bullish` / `Bearish` / `Neutral` with confidence 0–100% (PRD §6 F3). |
| FR-PRED-002 | C   | Inputs: technical indicators, volume changes, funding rates, open interest, historical price (PRD §6 F3). |
| FR-PRED-003 | C   | Predictions MUST be timestamped and stored so accuracy can be measured against realized outcomes. |
| FR-PRED-004 | C   | Model predictions MUST NOT be presented as guaranteed; UI MUST show confidence and a risk disclaimer. |

---

# 13. AI Market Insights (INS) — Phase 2

| ID         | Pri | Requirement |
|------------|-----|-------------|
| FR-INS-001 | C   | The system COULD compute a sentiment score from Twitter/X, Reddit, and crypto news (PRD §6 F8). |
| FR-INS-002 | C   | The system COULD produce a market summary and trending coins list. |
| FR-INS-003 | C   | All third-party content use MUST comply with the source's API terms. |

---

# 14. User Flows (expanded from PRD §7)

## 14.1 New user onboarding (MVP)

1. Sign up (FR-AUTH-001) → verification email (FR-AUTH-002).
2. Verify email (FR-AUTH-003 unlocks trading controls).
3. Create a strategy (FR-STR-001).
4. Run a backtest (FR-BT-001) → review metrics (FR-BT-002).
5. Enable paper trading (FR-PT-001).
6. Review performance on dashboard (FR-DASH-001).
7. *(Phase 2)* Connect exchange (FR-LT-001) → enable live trading (gated by FR-STR-005).

## 14.2 Strategy lifecycle

`Draft → Backtested → Paper → (Phase 2) Live → Disabled/Archived`

A strategy cannot skip from Draft directly to Live (FR-STR-005).

---

# 15. Cross-Cutting Functional Requirements

| ID         | Pri | Requirement |
|------------|-----|-------------|
| FR-X-001   | M   | All security-relevant actions (login, key connect, enable live, kill switch, role change) MUST be written to an immutable audit log (PRD §9). |
| FR-X-002   | M   | All monetary values MUST be stored and computed with fixed-precision decimals, never floats. |
| FR-X-003   | M   | All timestamps MUST be stored in UTC; display converts to user timezone. |
| FR-X-004   | M   | User-facing errors MUST be actionable and MUST NOT leak stack traces or secrets. |
| FR-X-005   | M   | The product MUST display a clear, persistent risk disclaimer: trading is high-risk; signals are not financial advice. |
| FR-X-006   | S   | A user SHOULD be able to export their trade history (CSV). |

---

# 16. Out of Scope (this release)

Per PRD §11 exclusions and §13 roadmap: AI predictions, social sentiment,
multi-exchange, mobile app, copy trading, AI strategy generator, institutional
features. Tracked in the PRD roadmap (Phases 2–4).

---

# 17. Open Questions / Assumptions to Confirm

1. **[ASSUMPTION]** Default quote currency is USDT; default paper balance 10,000 USDT.
2. **[ASSUMPTION]** Spot trading only in Phase 1 (no leverage/derivatives) — keeps risk and funding-rate complexity out of MVP.
3. **[OPEN]** Subscription/billing model (PRD §4 mentions revenue) is unspecified — out of FRD scope until defined.
4. **[OPEN]** Legal/regulatory posture for holding API keys and auto-execution — must be resolved before FR-LT-* ships.
5. **[ASSUMPTION]** Initial tracked symbol universe is a small curated list (e.g., top 10 by volume), not all Binance pairs.
