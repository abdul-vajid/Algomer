"""Trade Plan — turns price action into a beginner-friendly plan.

Instead of raw indicators, this produces a concrete, explainable plan:
  • buy zone / target zone / stop  — from real support/resistance (the levels
    where buyers/sellers actually reacted = crowd psychology), plus round numbers
  • risk/reward + position size     — the habit beginners skip
  • market mood (fear ↔ greed)      — a transparent read of crowd emotion from
    price movement (RSI, overextension, momentum)
  • plain-language coaching         — generated from the computed facts

Educational decision aid, NOT a prediction or financial advice. Levels break;
greed can stay greedy. The value is the *process* (plan entry/stop/target/size,
manage emotion), not a guaranteed outcome.
"""

from __future__ import annotations

import math

import pandas as pd
import psycopg

from research.edge_study import indicators as ind


def _df(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["open_time", "open", "high", "low", "close", "volume"])
    if not df.empty:
        df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
    return df


def _swings(df: pd.DataFrame, k: int = 3) -> list[float]:
    """Local swing highs/lows (turning points) — where price reversed."""
    highs, lows = df["high"].values, df["low"].values
    n = len(df)
    out: list[float] = []
    for i in range(k, n - k):
        win_h = highs[i - k:i + k + 1]
        win_l = lows[i - k:i + k + 1]
        if highs[i] == win_h.max():
            out.append(float(highs[i]))
        if lows[i] == win_l.min():
            out.append(float(lows[i]))
    return out


def _round_levels(price: float) -> list[float]:
    """Psychologically important round numbers near the current price."""
    step = 10 ** (math.floor(math.log10(price)) - 1) if price > 0 else 1
    base = round(price / step) * step
    return [base + step * d for d in (-2, -1, 0, 1, 2) if base + step * d > 0]


def _cluster(levels: list[float], tol_frac: float) -> list[dict]:
    """Group nearby levels into zones; touch-count = how often price reacted."""
    if not levels:
        return []
    levels = sorted(levels)
    zones: list[dict] = []
    cur = [levels[0]]
    for p in levels[1:]:
        if abs(p - cur[-1]) <= cur[-1] * tol_frac:
            cur.append(p)
        else:
            zones.append(_zone(cur))
            cur = [p]
    zones.append(_zone(cur))
    return zones


def _zone(members: list[float]) -> dict:
    lo, hi = min(members), max(members)
    if hi - lo < (lo * 0.002):  # widen single/tight clusters into a small band
        mid = (lo + hi) / 2
        lo, hi = mid * 0.997, mid * 1.003
    return {"lo": round(lo, 6), "hi": round(hi, 6), "mid": round((lo + hi) / 2, 6), "touches": len(members)}


def _mood(df: pd.DataFrame) -> dict:
    """Fear↔Greed (0-100) from price movement — transparent blend."""
    close = df["close"]
    rsi = float(ind.rsi(close, 14).iloc[-1])
    sma = float(ind.sma(close, 50).iloc[-1]) if len(close) >= 50 else float(close.mean())
    price = float(close.iloc[-1])
    ext = (price / sma - 1) if sma else 0.0           # stretch above the mean
    look = min(14, len(close) - 1)
    momentum = (price / float(close.iloc[-1 - look]) - 1) if look > 0 else 0.0

    ext_c = max(0.0, min(100.0, 50 + ext * 500))      # +10% over mean -> 100
    mom_c = max(0.0, min(100.0, 50 + momentum * 250))  # +20% run -> 100
    score = int(round(0.5 * rsi + 0.3 * ext_c + 0.2 * mom_c))
    score = max(0, min(100, score))

    if score >= 75:
        label, advice = "Extreme Greed", "Crowd is euphoric — the easy move is likely done. Don't chase; wait for a pullback into the buy zone."
    elif score >= 58:
        label, advice = "Greed", "Optimism is building. Be patient for a dip rather than buying the spike."
    elif score >= 43:
        label, advice = "Neutral", "No strong emotional edge. Let the plan (zones + stop) decide."
    elif score >= 25:
        label, advice = "Fear", "Nervous market. Often where better entries appear — but only with a defined stop."
    else:
        label, advice = "Extreme Fear", "Panic conditions. Bottoms can form here, but catching a falling knife is high-risk — size small."
    return {"score": score, "label": label, "advice": advice, "rsi": round(rsi, 1)}


def build_trade_plan(
    conn: psycopg.Connection, symbol: str, timeframe: str = "1h",
    capital: float = 10_000.0, risk_pct: float = 1.0,
) -> dict:
    from .market_data import load_candles_window

    rows = load_candles_window(conn, symbol, timeframe, 200)
    df = _df(rows)
    if len(df) < 30:
        raise ValueError("Not enough price history for a plan")

    price = float(df["close"].iloc[-1])
    tol = 0.006
    candidates = _swings(df) + _round_levels(price)
    zones = _cluster(candidates, tol)

    supports = sorted([z for z in zones if z["mid"] < price * 0.999], key=lambda z: -z["mid"])
    resistances = sorted([z for z in zones if z["mid"] > price * 1.001], key=lambda z: z["mid"])

    warnings: list[str] = []

    # buy zone: nearest support (or "around price" if none below)
    if supports:
        buy = supports[0]
        buy_zone = [buy["lo"], buy["hi"]]
    else:
        buy_zone = [round(price * 0.99, 6), round(price * 1.005, 6)]
        warnings.append("No clear support below — price is near recent lows; entry is higher-risk.")

    entry = price if buy_zone[0] <= price <= buy_zone[1] else round((buy_zone[0] + buy_zone[1]) / 2, 6)
    # stop just below the buy-zone support — where this idea is invalidated
    stop = round(buy_zone[0] * 0.995, 6)

    # target: nearest *meaningful* resistance (>=1.2% above entry), else a
    # measured move so the reward isn't trivially small
    meaningful = [z for z in resistances if z["mid"] >= entry * 1.012]
    if meaningful:
        tgt = meaningful[0]
        target_zone = [tgt["lo"], tgt["hi"]]
    else:
        target_zone = [round(entry * 1.05, 6), round(entry * 1.08, 6)]
        if not resistances:
            warnings.append("No overhead resistance (blue sky) — target is an estimated measured move.")
        else:
            warnings.append("Nearest resistance is very close — target shown is an estimated measured move.")

    risk_per_unit = entry - stop
    target_mid = (target_zone[0] + target_zone[1]) / 2
    rr = round((target_mid - entry) / risk_per_unit, 2) if risk_per_unit > 0 else None
    if rr is not None and rr < 1:
        warnings.append("Reward is smaller than risk here (R:R < 1) — a poor setup; consider waiting.")

    risk_amount = capital * risk_pct / 100.0
    if risk_per_unit > 0:
        qty = risk_amount / risk_per_unit
        notional = qty * entry
        capped = notional > capital
        if capped:
            qty = capital / entry
            notional = capital
    else:
        qty, notional, capped = 0.0, 0.0, False

    mood = _mood(df)

    sup_txt = (f"support around ${buy_zone[0]:,.4g}–${buy_zone[1]:,.4g} "
               f"(reacted {supports[0]['touches']}× before)") if supports else "no clear support below"
    res_txt = (f"resistance at ${target_zone[0]:,.4g}–${target_zone[1]:,.4g}") if resistances else "no overhead resistance"
    rationale = (
        f"{symbol} is trading near {sup_txt}; {res_txt}. "
        f"Risk/reward on this plan is {rr if rr is not None else 'n/a'}:1. "
        f"Market mood is {mood['label'].lower()} (RSI {mood['rsi']}). {mood['advice']} "
        f"Decide your exit (stop + target) before entering, and size so a loss is only "
        f"{risk_pct:g}% of capital."
    )

    return {
        "symbol": symbol, "timeframe": timeframe, "price": round(price, 6),
        "mood": mood,
        "buy_zone": buy_zone, "target_zone": target_zone, "stop": stop, "entry": entry,
        "risk_reward": rr,
        "position": {"qty": round(qty, 8), "notional": round(notional, 2),
                     "risk_amount": round(risk_amount, 2), "capped": capped},
        "supports": supports[:3], "resistances": resistances[:3],
        "rationale": rationale, "warnings": warnings,
    }
