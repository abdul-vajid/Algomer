# Edge Validation — Findings (Run 1)

**Date:** 2026-06-02
**Config:** timeframe `1d`, ~3 years (2023-06-04 → 2026-06-02), fees 10 bps +
slippage 5 bps (round-trip ≈ 0.30%), long/flat spot.
**Symbols:** BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT.
**Engine:** passes the no-lookahead self-test (`research.test_no_lookahead`).

## Raw results

| Symbol | Strategy | Return % | Sharpe | MaxDD % | Trades | In-Mkt % |
|--------|----------|---------:|-------:|--------:|-------:|---------:|
| BTC | **Buy & Hold** | **157.5** | 0.91 | -49.5 | 1 | 100 |
| BTC | EMA 20/50 | 96.3 | 0.83 | -40.9 | 10 | 58 |
| BTC | EMA 9/21 | 147.1 | **1.07** | **-27.6** | 24 | 55 |
| BTC | MACD 12/26/9 | 56.0 | 0.64 | -35.8 | 39 | 47 |
| BTC | RSI Reversion | 29.8 | 0.43 | -20.9 | 5 | 45 |
| ETH | **Buy & Hold** | 4.7 | 0.35 | -63.8 | 1 | 100 |
| ETH | **EMA 20/50** | **76.8** | **0.67** | -46.2 | 9 | 45 |
| ETH | EMA 9/21 | 50.1 | 0.53 | -51.9 | 22 | 46 |
| ETH | MACD 12/26/9 | -22.8 | 0.03 | -59.7 | 42 | 48 |
| ETH | RSI Reversion | -38.3 | -0.13 | -51.8 | 4 | 49 |
| BNB | **Buy & Hold** | 123.3 | 0.77 | -55.4 | 1 | 100 |
| BNB | **EMA 20/50** | **298.4** | **1.32** | **-33.8** | 6 | 54 |
| BNB | EMA 9/21 | 81.5 | 0.69 | -42.3 | 29 | 55 |
| BNB | MACD 12/26/9 | 91.2 | 0.75 | -31.1 | 36 | 51 |
| BNB | RSI Reversion | 9.6 | 0.25 | -38.5 | 4 | 45 |
| SOL | **Buy & Hold** | **264.4** | 0.93 | -70.3 | 1 | 100 |
| SOL | **EMA 9/21** | **490.1** | **1.27** | -52.2 | 20 | 51 |
| SOL | EMA 20/50 | 232.6 | 0.95 | -58.1 | 10 | 50 |
| SOL | MACD 12/26/9 | 186.2 | 0.88 | -63.0 | 37 | 51 |
| SOL | RSI Reversion | 20.4 | 0.36 | -53.9 | 3 | 26 |

**Beat Buy & Hold on return (net of costs):** EMA 20/50 → 2/4, EMA 9/21 → 2/4,
MACD → 0/4, RSI Reversion → 0/4.

## Interpretation

**1. On raw return, no strategy reliably beats buy-and-hold.** Over this strong
bull-trending window, holding wins or ties on 2 of 4 assets, and *every* MACD
and RSI-reversion variant underperforms. This is the expected, sobering result:
textbook indicators do not, by themselves, mint money. It validates the PRD's
decision to keep "AI predictions" out of the MVP — but it also means the tagline
promise ("discover profitable opportunities") is **not yet supported by
evidence.**

**2. The real signal is in risk-adjusted terms, and it's encouraging.** The EMA
trend-following crossovers repeatedly deliver **higher Sharpe and materially
smaller drawdowns** while in the market only ~half the time:

- BTC EMA 9/21: Sharpe 1.07 vs 0.91, drawdown **-27.6% vs -49.5%** — nearly half
  the pain for ~93% of the return.
- BNB EMA 20/50: beats B&H on *both* return (298% vs 123%) *and* drawdown
  (-34% vs -55%).

For a product whose users are real people who panic-sell at the bottom (PRD §3),
**cutting drawdown roughly in half is a genuine, sellable value proposition** —
arguably more so than chasing raw return.

**3. RSI mean-reversion is the clear loser** in a trending regime (it fights the
trend) and trades too rarely to trust (3–5 trades). MACD overtrades (≈40 trades)
and bleeds on costs without compensating return.

## Verdict

**Conditional GO, reframed.** The honest evidence does not support "beat the
market on return," but it does support **"trend-following materially improves
risk-adjusted outcomes and drawdown."** That is a defensible MVP thesis.

Recommended positioning: lead with **risk-managed trend-following** (EMA
crossovers + drawdown control), not "AI that finds alpha." Drop or deprioritise
RSI-reversion and raw MACD as standalone signals.

## Required before relying on this

This is **one regime (a bull market) on four survivor coins** — the weakest
possible evidence. Do not build live trading on it until:

1. **Walk-forward / out-of-sample** (FR-BT-007) — does EMA 9/21 hold up when
   parameters are chosen on past data and tested on unseen data?
2. **Bear/chop regimes** — re-run across 2021–2022 and sideways periods.
3. **Parameter sensitivity** — is 9/21 special, or did we just pick the winner
   post hoc? Sweep the grid; a robust edge is a *plateau*, not a *spike*.
4. **More symbols** incl. delisted ones (survivorship).
5. **Cost stress** — double the fees/slippage and see what survives.

Until then: signals + paper trading only. No live execution.
