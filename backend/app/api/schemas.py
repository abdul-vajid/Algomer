"""Request/response models for the API."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Rule = Literal["buy_and_hold", "ema_crossover", "macd_crossover", "rsi_reversion", "donchian"]


class BacktestRequest(BaseModel):
    symbol: str = Field(..., examples=["BTC/USDT"])
    timeframe: str = "1d"
    rule: Rule = "ema_crossover"
    params: dict[str, Any] = Field(default_factory=dict, examples=[{"fast": 9, "slow": 21}])
    start_capital: float = Field(10_000.0, gt=0)
    fee_bps: float = Field(10.0, ge=0)
    slippage_bps: float = Field(5.0, ge=0)
    lookback_days: int = Field(0, ge=0, description="0 = default window for the timeframe")
    sl_pct: float = Field(0.0, ge=0, description="stop-loss %, 0 = off")
    tp_pct: float = Field(0.0, ge=0, description="take-profit %, 0 = off")
    direction: Literal["long", "short", "both"] = "long"
    leverage: float = Field(1.0, ge=1, le=50)


class OptimizeOut(BaseModel):
    results: list[dict[str, Any]]
    warning: str
    range: list[str]


class BacktestSummary(BaseModel):
    id: str
    symbol: Optional[str]
    rule: Optional[str]
    status: str
    metrics: Optional[dict[str, Any]]
    created_at: str


class BacktestDetail(BacktestSummary):
    config: dict[str, Any]
    equity_curve: list[dict[str, Any]]


class TradeOut(BaseModel):
    side: str
    entry_time: str
    entry_price: float
    exit_time: Optional[str]
    exit_price: Optional[float]
    qty: float
    fees: float
    pnl: Optional[float]
    exit_reason: Optional[str]


class SymbolOut(BaseModel):
    canonical: str
    base: str
    quote: str
    active: bool


class CandleOut(BaseModel):
    open_time: str
    open: float
    high: float
    low: float
    close: float
    volume: float


class PriceOut(BaseModel):
    symbol: str
    price: float
    change_pct_24h: float
    high_24h: float
    low_24h: float


class SignalOut(BaseModel):
    symbol: str
    timeframe: str
    rule: str
    signal: str
    confidence: int
    candle_close: str
    params: Optional[dict[str, Any]] = None


AlertKind = Literal["signal", "rsi", "price"]


class AlertCreate(BaseModel):
    symbol: str = Field(..., examples=["BTC/USDT"])
    timeframe: str = "1h"
    kind: AlertKind
    config: dict[str, Any]
    note: Optional[str] = None


class AlertOut(BaseModel):
    id: str
    symbol: str
    timeframe: str
    kind: str
    config: dict[str, Any]
    note: Optional[str]
    enabled: bool
    last_fired_at: Optional[str]
    created_at: str


class AlertEventOut(BaseModel):
    id: int
    message: str
    symbol: Optional[str]
    read: bool
    triggered_at: str


class ScannerRow(BaseModel):
    symbol: str
    price: Optional[float]
    change_pct_24h: Optional[float]
    signals: dict[str, dict[str, Any]]  # rule -> {signal, confidence}


StrategyRule = Literal["buy_and_hold", "ema_crossover", "macd_crossover", "rsi_reversion", "donchian"]


class StrategyCreate(BaseModel):
    name: str
    symbol: str = Field(..., examples=["BTC/USDT"])
    timeframe: str = "1d"
    rule: StrategyRule = "ema_crossover"
    params: dict[str, Any] = Field(default_factory=dict)
    allocation: float = Field(1.0, gt=0, le=1)
    sl_pct: float = Field(0, ge=0)
    tp_pct: float = Field(0, ge=0)
    fee_bps: float = Field(10.0, ge=0)
    slippage_bps: float = Field(5.0, ge=0)


class PaperSummary(BaseModel):
    active: bool
    initial_capital: float
    equity: float
    return_pct: float


class StrategyOut(BaseModel):
    id: str
    name: str
    status: str
    mode: str
    enabled: bool
    config: dict[str, Any]
    created_at: str
    paper: Optional[PaperSummary] = None


class PaperPosition(BaseModel):
    symbol: str
    qty: float
    entry_price: float
    current_price: float
    unrealized_pnl: float


class PaperStatus(BaseModel):
    active: bool
    initial_capital: float
    cash: float
    equity: float
    return_pct: float
    position: Optional[PaperPosition] = None
    trades: list[TradeOut] = []


class MoodOut(BaseModel):
    score: int
    label: str
    advice: str
    rsi: float


class ZoneOut(BaseModel):
    lo: float
    hi: float
    mid: float
    touches: int


class PlanPosition(BaseModel):
    qty: float
    notional: float
    risk_amount: float
    capped: bool


class ConfluenceItem(BaseModel):
    name: str
    signal: str               # bullish | bearish | neutral
    reading: str
    agree: Optional[bool]      # vs the proposed direction; None = neutral


class Confluence(BaseModel):
    items: list[ConfluenceItem]
    agree: int
    total: int
    pct: int


class PriceAction(BaseModel):
    structure: str
    location: str
    momentum: str
    volume: str
    note: str
    range_pct: int


class TradePlanOut(BaseModel):
    symbol: str
    timeframe: str
    price: float
    direction: str            # long | short | none
    trend: str
    verdict: str              # take | wait
    confidence: int
    verdict_reason: str
    analysis: str
    ai_used: bool
    mood: MoodOut
    entry_zone: Optional[list[float]]
    target_zone: Optional[list[float]]
    stop: Optional[float]
    entry: Optional[float]
    risk_reward: Optional[float]
    position: PlanPosition
    supports: list[ZoneOut]
    resistances: list[ZoneOut]
    confluence: Confluence
    price_action: PriceAction
    psychology: list[str]
    hints: list[str]
    reasons: list[dict[str, Any]]
    warnings: list[str]


class PositionCreate(BaseModel):
    symbol: str = Field(..., examples=["BTC/USDT"])
    direction: Literal["long", "short"]
    margin: float = Field(..., gt=0, description="capital committed (USDT)")
    leverage: float = Field(1.0, ge=1, le=50)
    stop: Optional[float] = None
    target: Optional[float] = None
    plan: Optional[dict[str, Any]] = None


class PositionOut(BaseModel):
    id: str
    symbol: str
    direction: str
    leverage: float
    entry_price: float
    qty: float
    margin: float
    notional: float
    stop: Optional[float]
    target: Optional[float]
    liquidation: Optional[float]
    status: str
    mark_price: float
    pnl: float
    return_pct: float
    exit_reason: Optional[str] = None
    opened_at: str
    closed_at: Optional[str]
