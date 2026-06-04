"""AI analyst — turns computed market facts into a realistic verdict + reasoning.

Uses OpenAI (REST, no SDK dependency). Given the engine's facts (trend, S/R,
RSI, mood, risk/reward, recent price action), the model decides TAKE or WAIT,
a confidence, and a short human-readable analysis. It is told NOT to invent
price levels — only reason about the facts — so the numbers stay trustworthy.

Cached per (symbol, timeframe, candle) so viewing a plan repeatedly doesn't
re-bill. Degrades gracefully: returns None if no key or any failure, and the
caller falls back to the deterministic verdict.
"""

from __future__ import annotations

import json
import time

import requests

from ..core.db import env

_CACHE: dict[str, tuple[float, dict]] = {}
_TTL = 900  # seconds

SYSTEM = (
    "You are a seasoned, skeptical crypto trading analyst helping a beginner. "
    "You are given computed market facts for one coin. Decide whether to TAKE "
    "the proposed trade now or WAIT, with a confidence (0-100), and a concise "
    "2–4 sentence analysis in plain English. Be realistic: most setups are NOT "
    "worth taking — prefer WAIT unless trend, risk/reward and crowd emotion line "
    "up. Don't chase greed; don't catch falling knives. Respect the proposed "
    "direction (long/short/none); if direction is 'none', you should almost "
    "always WAIT. Do NOT invent price numbers — reason only from the facts. "
    "Respond as JSON: {\"verdict\":\"take\"|\"wait\",\"confidence\":<int>,"
    "\"analysis\":\"<text>\"}."
)


def _model() -> str:
    return env("OPENAI_MODEL") or "gpt-4o-mini"


_REVIEW_SYSTEM = (
    "You are a quantitative trading mentor reviewing a backtest for a beginner. "
    "Given the config and result metrics, write a candid 3-5 sentence verdict: is "
    "this strategy worth trading or not, and why. Be skeptical and specific — call "
    "out red flags: too few trades to be significant (<30), worse than buy & hold, "
    "high fee drag, deep drawdown, long losing streaks, suspiciously high returns "
    "(likely overfit), or reliance on leverage. End with one practical next step. "
    "Plain English, no hype. Do not restate every number; interpret them."
)


def review_backtest(facts: dict) -> str | None:
    """Plain-English AI verdict on a backtest result. None if no key/unavailable."""
    key = env("OPENAI_API_KEY")
    if not key:
        return None
    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": _model(),
                "messages": [
                    {"role": "system", "content": _REVIEW_SYSTEM},
                    {"role": "user", "content": json.dumps(facts, default=str)},
                ],
                "temperature": 0.4,
                "max_tokens": 320,
            },
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def analyze(facts: dict, cache_key: str) -> dict | None:
    key = env("OPENAI_API_KEY")
    if not key:
        return None

    hit = _CACHE.get(cache_key)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]

    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": _model(),
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": json.dumps(facts)},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.3,
                "max_tokens": 350,
            },
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        out = {
            "verdict": "take" if str(data.get("verdict", "")).lower() == "take" else "wait",
            "confidence": max(0, min(100, int(data.get("confidence", 50)))),
            "analysis": str(data.get("analysis", "")).strip(),
        }
        _CACHE[cache_key] = (time.time(), out)
        return out
    except Exception:
        return None
