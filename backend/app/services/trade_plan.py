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


def _confluence(df: pd.DataFrame, direction: str) -> dict:
    """Score how many indicators agree with the proposed direction."""
    close = df["close"]
    price = float(close.iloc[-1])
    e20 = float(ind.ema(close, 20).iloc[-1])
    e50 = float(ind.ema(close, 50).iloc[-1]) if len(close) >= 50 else float(close.mean())
    sma50 = float(ind.sma(close, 50).iloc[-1]) if len(close) >= 50 else float(close.mean())
    m = ind.macd(close)
    macd_line, sig = float(m["macd"].iloc[-1]), float(m["signal"].iloc[-1])
    r = float(ind.rsi(close, 14).iloc[-1])
    look = min(10, len(close) - 1)
    roc = (price / float(close.iloc[-1 - look]) - 1) if look > 0 else 0.0
    vnow = float(df["volume"].iloc[-1])
    vavg = float(df["volume"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else vnow
    last_up = float(df["close"].iloc[-1]) >= float(df["open"].iloc[-1])

    items: list[dict] = []

    def add(name: str, signal: str, reading: str):
        agree = None if signal == "neutral" else (
            (signal == "bullish" and direction == "long") or (signal == "bearish" and direction == "short")
        )
        items.append({"name": name, "signal": signal, "reading": reading, "agree": agree})

    add("Trend (EMA 20/50)", "bullish" if e20 > e50 else "bearish",
        f"EMA20 {'above' if e20 > e50 else 'below'} EMA50")
    add("Price vs 50-MA", "bullish" if price > sma50 else "bearish",
        f"price {'above' if price > sma50 else 'below'} the 50-period average")
    add("MACD", "bullish" if macd_line > sig else "bearish",
        f"MACD line {'above' if macd_line > sig else 'below'} signal")
    rsi_sig = "bullish" if r >= 55 else "bearish" if r <= 45 else "neutral"
    rsi_extra = " (overbought)" if r > 70 else " (oversold)" if r < 30 else ""
    add("RSI (14)", rsi_sig, f"RSI {r:.0f}{rsi_extra}")
    add("Momentum (10-bar)", "bullish" if roc > 0.002 else "bearish" if roc < -0.002 else "neutral",
        f"{roc * 100:+.1f}% over last {look} bars")
    vol_sig = ("bullish" if last_up else "bearish") if vnow > vavg * 1.1 else "neutral"
    add("Volume", vol_sig, f"{'above' if vnow > vavg else 'below'} 20-bar average")

    relevant = [i for i in items if i["agree"] is not None]
    agree = sum(1 for i in relevant if i["agree"])
    total = len(relevant)
    pct = round(agree / total * 100) if total else 0
    return {"items": items, "agree": agree, "total": total, "pct": pct}


def _price_action(df: pd.DataFrame, price: float, hi_n: float, lo_n: float, change_14: float) -> dict:
    """Plain-language read of structure, location-in-range, momentum, volume."""
    swings_hi = [float(df["high"].iloc[i]) for i in range(3, len(df) - 3)
                 if df["high"].iloc[i] == df["high"].iloc[i - 3:i + 4].max()][-3:]
    swings_lo = [float(df["low"].iloc[i]) for i in range(3, len(df) - 3)
                 if df["low"].iloc[i] == df["low"].iloc[i - 3:i + 4].min()][-3:]
    hh = len(swings_hi) >= 2 and swings_hi[-1] > swings_hi[-2]
    hl = len(swings_lo) >= 2 and swings_lo[-1] > swings_lo[-2]
    lh = len(swings_hi) >= 2 and swings_hi[-1] < swings_hi[-2]
    ll = len(swings_lo) >= 2 and swings_lo[-1] < swings_lo[-2]
    if hh and hl:
        structure = "higher highs & higher lows — a healthy uptrend"
    elif lh and ll:
        structure = "lower highs & lower lows — a clear downtrend"
    else:
        structure = "mixed highs/lows — choppy, no clean trend"

    rng = (price - lo_n) / (hi_n - lo_n) if hi_n > lo_n else 0.5
    location = ("near the bottom of its recent range (close to support)" if rng < 0.3
                else "near the top of its recent range (close to resistance)" if rng > 0.7
                else "mid-range")
    vnow = float(df["volume"].iloc[-1])
    vavg = float(df["volume"].rolling(20).mean().iloc[-1]) if len(df) >= 20 else vnow
    volume = "above-average participation" if vnow > vavg * 1.1 else "below-average (quiet) volume"
    momentum = f"{change_14:+.1f}% over the last 14 bars"
    note = (f"Price is {location}; structure shows {structure.split('—')[0].strip()}. "
            f"Momentum {momentum} on {volume}.")
    return {"structure": structure, "location": location, "momentum": momentum,
            "volume": volume, "note": note, "range_pct": round(rng * 100)}


def _psychology(direction: str, verdict: str, mood: dict, rr, conf_pct: int) -> list[str]:
    out: list[str] = []
    if verdict == "wait":
        out.append("Doing nothing is a position. The itch to 'just take something' is FOMO — protect your capital and wait for your setup.")
    if direction == "short" and mood["score"] <= 25:
        out.append("Shorting into extreme fear risks a violent short-squeeze bounce. Chasing weakness here is how shorts get trapped.")
    if direction == "long" and mood["score"] >= 75:
        out.append("Buying into euphoria is how tops trap people. The crowd feels safest right before the turn.")
    if conf_pct < 60:
        out.append("Indicators disagree — low-conviction trades are where overtrading and death-by-a-thousand-cuts losses come from.")
    out.append("Decide your exit (stop AND target) before you enter — emotion makes in-the-moment exits worse than planned ones.")
    out.append("Leverage multiplies your stress as much as your P&L. If a position keeps you checking your phone, it's too big.")
    return out[:4]


def _verdict_reasons(direction: str, rr, mood: dict, confluence: dict) -> list[dict]:
    """Transparent, deterministic factors behind the verdict. Each is {text, ok}
    where ok=True supports a TAKE, False is a reason to WAIT, None is neutral."""
    out: list[dict] = []
    if direction == "none":
        out.append({"text": "No clear trend — market is ranging", "ok": False})
        return out
    if rr is None:
        out.append({"text": "No valid risk/reward", "ok": False})
    elif rr >= 2:
        out.append({"text": f"Strong risk/reward {rr}:1", "ok": True})
    elif rr >= 1.5:
        out.append({"text": f"Acceptable risk/reward {rr}:1", "ok": True})
    else:
        out.append({"text": f"Weak risk/reward {rr}:1 (want ≥ 1.5)", "ok": False})

    pct, a, t = confluence["pct"], confluence["agree"], confluence["total"]
    if pct >= 80:
        out.append({"text": f"Indicators strongly agree ({a}/{t})", "ok": True})
    elif pct < 50:
        out.append({"text": f"Indicators mixed ({a}/{t} agree)", "ok": False})
    else:
        out.append({"text": f"Indicators partly agree ({a}/{t})", "ok": None})

    if direction == "long" and mood["score"] >= 75:
        out.append({"text": "Buying into extreme greed — chase risk", "ok": False})
    elif direction == "short" and mood["score"] <= 25:
        out.append({"text": "Shorting into extreme fear — bounce/squeeze risk", "ok": False})
    return out


def _hints(direction: str, plan_has_levels: bool, rr) -> list[str]:
    out = [
        "Wait for price to reach the entry zone — chasing a move that already ran is the #1 beginner mistake.",
        "Your stop is where the idea is proven wrong. If it's hit, accept the small loss and move on.",
        "Size from your stop distance, not a gut feeling — risk ~1% of capital per trade.",
    ]
    if rr is not None and rr >= 2:
        out.append(f"With ~{rr}:1 reward-to-risk, you can be wrong more than half the time and still come out ahead.")
    if direction == "short":
        out.append("Shorts can squeeze fast — keep stops tight and don't add to a losing short.")
    return out[:4]


def build_trade_plan(
    conn: psycopg.Connection, symbol: str, timeframe: str = "1h",
    capital: float = 10_000.0, risk_pct: float = 1.0,
) -> dict:
    from .market_data import load_candles_window

    rows = load_candles_window(conn, symbol, timeframe, 200)
    df = _df(rows)
    if len(df) < 30:
        raise ValueError("Not enough price history for a plan")

    from . import ai

    close = df["close"]
    price = float(close.iloc[-1])
    candle_close = pd.Timestamp(df["open_time"].iloc[-1]).isoformat()

    candidates = _swings(df) + _round_levels(price)
    zones = _cluster(candidates, 0.006)
    supports = sorted([z for z in zones if z["mid"] < price * 0.999], key=lambda z: -z["mid"])
    resistances = sorted([z for z in zones if z["mid"] > price * 1.001], key=lambda z: z["mid"])

    # --- trend / bias (direction) ---------------------------------------
    e20 = float(ind.ema(close, 20).iloc[-1])
    e50 = float(ind.ema(close, 50).iloc[-1]) if len(close) >= 50 else float(close.mean())
    sma50 = float(ind.sma(close, 50).iloc[-1]) if len(close) >= 50 else float(close.mean())
    if price > sma50 and e20 > e50:
        trend, direction = "uptrend", "long"
    elif price < sma50 and e20 < e50:
        trend, direction = "downtrend", "short"
    else:
        trend, direction = "range", "none"

    warnings: list[str] = []
    risk_amount = capital * risk_pct / 100.0
    entry_zone = target_zone = None
    entry = stop = rr = None
    qty = notional = 0.0
    capped = False

    if direction == "long":
        if supports:
            entry_zone = [supports[0]["lo"], supports[0]["hi"]]
        else:
            entry_zone = [round(price * 0.99, 6), round(price * 1.005, 6)]
            warnings.append("No clear support below — entry is higher-risk.")
        entry = price if entry_zone[0] <= price <= entry_zone[1] else round(sum(entry_zone) / 2, 6)
        stop = round(entry_zone[0] * 0.995, 6)
        meaningful = [z for z in resistances if z["mid"] >= entry * 1.012]
        target_zone = [meaningful[0]["lo"], meaningful[0]["hi"]] if meaningful else [round(entry * 1.05, 6), round(entry * 1.08, 6)]
        if not meaningful:
            warnings.append("Nearest resistance is close/absent — target is an estimated measured move.")
        risk_per_unit = entry - stop
        tgt_mid = sum(target_zone) / 2
        rr = round((tgt_mid - entry) / risk_per_unit, 2) if risk_per_unit > 0 else None

    elif direction == "short":
        if resistances:
            entry_zone = [resistances[0]["lo"], resistances[0]["hi"]]
        else:
            entry_zone = [round(price * 0.995, 6), round(price * 1.01, 6)]
            warnings.append("No clear resistance above — short entry is higher-risk.")
        entry = price if entry_zone[0] <= price <= entry_zone[1] else round(sum(entry_zone) / 2, 6)
        stop = round(entry_zone[1] * 1.005, 6)
        meaningful = [z for z in supports if z["mid"] <= entry * 0.988]
        target_zone = [meaningful[0]["lo"], meaningful[0]["hi"]] if meaningful else [round(entry * 0.92, 6), round(entry * 0.95, 6)]
        if not meaningful:
            warnings.append("Nearest support is close/absent — target is an estimated measured move.")
        risk_per_unit = stop - entry
        tgt_mid = sum(target_zone) / 2
        rr = round((entry - tgt_mid) / risk_per_unit, 2) if risk_per_unit > 0 else None
    else:
        warnings.append("No clear trend (price is ranging/chopping) — no high-quality trade right now.")

    if entry is not None and stop is not None:
        rpu = abs(entry - stop)
        if rpu > 0:
            qty = risk_amount / rpu
            notional = qty * entry
            if notional > capital:
                qty, notional, capped = capital / entry, capital, True

    mood = _mood(df)

    # recent ("old data") context for the analyst
    win = close.tail(120)
    hi_n, lo_n = float(df["high"].tail(120).max()), float(df["low"].tail(120).min())
    look = min(14, len(close) - 1)
    change_14 = round((price / float(close.iloc[-1 - look]) - 1) * 100, 1) if look > 0 else 0.0

    # deterministic verdict/confidence (fallback if AI unavailable)
    det_verdict = "take" if (direction != "none" and rr is not None and rr >= 1.5) else "wait"
    conf = 45
    if rr is not None:
        conf += 18 if rr >= 2 else 8 if rr >= 1.5 else -10
    if direction == "long" and mood["score"] >= 75:
        conf -= 15
    if direction == "short" and mood["score"] <= 25:
        conf -= 15
    if entry_zone and direction != "none":
        touches = (supports[0]["touches"] if direction == "long" and supports else
                   resistances[0]["touches"] if direction == "short" and resistances else 1)
        conf += min(12, touches * 4)
    conf = max(5, min(95, conf))

    confluence = _confluence(df, direction)
    price_action = _price_action(df, price, hi_n, lo_n, change_14)
    psychology = _psychology(direction, det_verdict, mood, rr, confluence["pct"])
    hints = _hints(direction, entry_zone is not None, rr)
    reasons = _verdict_reasons(direction, rr, mood, confluence)

    facts = {
        "symbol": symbol, "timeframe": timeframe, "price": round(price, 6),
        "trend": trend, "proposed_direction": direction,
        "entry_zone": entry_zone, "target_zone": target_zone, "stop": stop,
        "risk_reward": rr, "mood": {"score": mood["score"], "label": mood["label"], "rsi": mood["rsi"]},
        "indicator_confluence": {"agree": confluence["agree"], "total": confluence["total"],
                                  "items": [{"name": i["name"], "signal": i["signal"], "agree": i["agree"]} for i in confluence["items"]]},
        "price_action": {"structure": price_action["structure"], "location": price_action["location"],
                          "momentum": price_action["momentum"], "volume": price_action["volume"]},
        "supports": [{"lo": z["lo"], "hi": z["hi"], "touches": z["touches"]} for z in supports[:3]],
        "resistances": [{"lo": z["lo"], "hi": z["hi"], "touches": z["touches"]} for z in resistances[:3]],
        "recent": {"high_120": round(hi_n, 6), "low_120": round(lo_n, 6),
                    "pct_from_high": round((price / hi_n - 1) * 100, 1) if hi_n else 0.0,
                    "change_last_14_bars_pct": change_14},
        "deterministic_verdict": det_verdict,
    }
    ai_out = ai.analyze(facts, f"{symbol}|{timeframe}|{candle_close}|{direction}")

    if ai_out:
        verdict, confidence, analysis, ai_used = ai_out["verdict"], ai_out["confidence"], ai_out["analysis"], True
        verdict_reason = ai_out.get("reason") or ""
    else:
        verdict, confidence, ai_used = det_verdict, conf, False
        dirn = {"long": "long (buy)", "short": "short (sell)", "none": "no trade"}[direction]
        analysis = (
            f"{symbol} is in a {trend}; bias is {dirn}. "
            + (f"Risk/reward ~{rr}:1. " if rr is not None else "")
            + f"Market mood is {mood['label'].lower()} (RSI {mood['rsi']}). {mood['advice']} "
            + ("This looks like a reasonable setup — stick to the stop and size for a "
               f"{risk_pct:g}% max loss." if verdict == "take"
               else "Not a high-quality setup right now; waiting is often the better trade.")
        )
        # fallback reason: the strongest WAIT factor, or a TAKE summary
        neg = [r["text"] for r in reasons if r["ok"] is False]
        verdict_reason = neg[0] if (verdict == "wait" and neg) else (
            "Trend, risk/reward and indicators align" if verdict == "take" else "Low-quality setup")

    return {
        "symbol": symbol, "timeframe": timeframe, "price": round(price, 6),
        "direction": direction, "trend": trend,
        "verdict": verdict, "confidence": confidence, "verdict_reason": verdict_reason,
        "analysis": analysis, "ai_used": ai_used,
        "mood": mood,
        "entry_zone": entry_zone, "target_zone": target_zone, "stop": stop, "entry": entry,
        "risk_reward": rr,
        "position": {"qty": round(qty, 8), "notional": round(notional, 2),
                     "risk_amount": round(risk_amount, 2), "capped": capped},
        "supports": supports[:3], "resistances": resistances[:3],
        "confluence": confluence, "price_action": price_action,
        "psychology": psychology, "hints": hints, "reasons": reasons,
        "warnings": warnings,
    }
