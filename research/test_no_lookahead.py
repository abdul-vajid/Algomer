"""Lookahead-detection test (FR-BT-005 acceptance criterion).

The engine's only job re: lookahead is to NOT let a position earn the return of
the very bar on which it was decided. We hand it an *honest* target — long iff
the current, already-closed bar was up — which uses only data available at
decision time. A correct engine holds that position on the *next* bar (mere
momentum on a random walk: near break-even). A buggy engine that dropped the
one-bar shift would instead be long during every up-bar => astronomical return.

So: this target must produce a SANE return. A blow-up means the shift is gone.

This is the CI gate the TDD §8.2 mandates. Run:
    python -m research.test_no_lookahead
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from research.edge_study.backtest import run_backtest


def _synthetic(n: int = 500, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rets = rng.normal(0.0, 0.02, n)
    close = 100.0 * np.exp(np.cumsum(rets))
    times = pd.date_range("2022-01-01", periods=n, freq="D", tz="UTC")
    return pd.DataFrame(
        {
            "open_time": times,
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": 1.0,
        }
    )


def test_no_lookahead() -> None:
    df = _synthetic()
    cur_ret = df["close"].pct_change()      # current (closed) bar's return — known at decision
    target = (cur_ret > 0).astype(float)    # honest: long iff the bar that just closed was up

    res = run_backtest(df, target, fee_bps=0.0, slippage_bps=0.0)
    total_return = res.equity.iloc[-1] / res.start_capital - 1.0

    # Correct engine: this is momentum on a random walk -> roughly break-even.
    # If the one-bar shift were missing, the same target would capture every
    # up-bar and compound to an astronomical number.
    assert total_return < 5.0, (
        f"LOOKAHEAD DETECTED: target achieved {total_return:.1%} — the engine "
        "let a position earn the return of the bar it was decided on."
    )
    print(f"OK — no lookahead. Honest momentum target realised {total_return:+.1%} "
          "(no future foresight leaked through the engine).")


if __name__ == "__main__":
    test_no_lookahead()
