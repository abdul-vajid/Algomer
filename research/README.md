# Algomer — Edge Validation Study

This is the **decision gate** from [TDD §16](../docs/TDD.md): before building the
platform, prove (or disprove) that the PRD's candidate rule-based strategies
have a real edge after realistic costs. It is deliberately self-contained — only
`pandas`, `numpy`, `requests` — and mirrors the production backtester's design
([TDD §8.2](../docs/TDD.md)).

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r research/requirements.txt

# the honest-engine self-test (FR-BT-005) — should print "OK — no lookahead"
python -m research.test_no_lookahead

# the study
python -m research.run_edge_study
python -m research.run_edge_study --symbols BTCUSDT ETHUSDT --timeframe 4h --days 540
```

Data is fetched from Binance's public REST API (no key) and cached under
`research/.cache/` (git-ignored), so reruns are fast and reproducible.

## What it does

| File | Role |
|------|------|
| `edge_study/data.py` | Fetch + cache OHLCV from Binance (TDD §7 contract) |
| `edge_study/indicators.py` | RSI, EMA, MACD (FR-MKT-007) |
| `edge_study/strategies.py` | Candidate rules → target position; long/flat, spot |
| `edge_study/backtest.py` | Honest event-driven engine: 1-bar shift (no lookahead), fees + slippage, per-trade ledger |
| `edge_study/metrics.py` | Return, CAGR, Sharpe, Max DD, Win %, Profit Factor (FR-BT-002) |
| `run_edge_study.py` | Runs every strategy vs. Buy & Hold across symbols, prints verdict |
| `test_no_lookahead.py` | CI gate proving the engine doesn't peek at the future |

## How to read the result

- **Buy & Hold is the bar to beat.** A strategy that doesn't beat it *net of
  costs* is not adding value — it's adding risk and fees.
- **Don't look at return alone.** Sharpe (risk-adjusted) and Max Drawdown matter
  more for a product real users will hold through a crash.
- **A "yes" is a hypothesis, not a conclusion.** Beating B&H on a few symbols in
  one market regime can be luck or curve-fitting. Confirm with walk-forward
  (FR-BT-007), more symbols, more regimes, and parameter-sensitivity sweeps
  before building on it.
- **A "no" is decisive enough to act on:** it means the *strategy set* needs
  rethinking (better signals, regime filters, position sizing) — not that the
  platform is wrong.

## Findings so far

See [FINDINGS.md](FINDINGS.md) for the recorded result of the first run and its
interpretation.

## Caveats / what this study does NOT yet do

- Long/flat only (no shorting, no leverage) — matches the MVP assumption.
- Close-to-close fill accounting with a flat slippage model (production should
  test open-fill and volatility-scaled slippage).
- No walk-forward or out-of-sample split yet (FR-BT-007) — next step.
- No statistical-significance test on the number of trades (FR-BT-010).
- Survivorship: only currently-listed symbols are tested.
