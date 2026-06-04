export interface SymbolOut {
  canonical: string;
  base: string;
  quote: string;
  active: boolean;
}

export interface Metrics {
  total_return_pct: number | null;
  net_profit: number | null;
  cagr_pct: number | null;
  sharpe: number | null;
  max_drawdown_pct: number | null;
  win_rate_pct: number | null;
  profit_factor: number | null;
  num_trades: number;
  time_in_market_pct: number | null;
  // intraday extras
  trades_per_day?: number;
  avg_hold_hours?: number | null;
  expectancy?: number;
  avg_win?: number;
  avg_loss?: number;
  max_consecutive_losses?: number;
  total_fees?: number;
  fee_drag_pct?: number;
  elapsed_days?: number;
  benchmark_return_pct?: number | null;
  beats_buy_hold?: boolean;
  benchmark_curve?: EquityPoint[];
  ai_review?: string;
}

export interface OptimizeResult {
  results: {
    params: Record<string, number>;
    return_pct: number | null;
    sharpe: number | null;
    max_drawdown_pct: number | null;
    win_rate_pct: number | null;
    num_trades: number;
  }[];
  warning: string;
  range: string[];
}

export interface BacktestSummary {
  id: string;
  symbol: string | null;
  rule: string | null;
  status: string;
  metrics: Metrics | null;
  created_at: string;
}

export interface EquityPoint {
  t: string;
  equity: number;
}

export interface BacktestDetail extends BacktestSummary {
  config: Record<string, unknown>;
  equity_curve: EquityPoint[];
}

export interface Trade {
  side: string;
  entry_time: string;
  entry_price: number;
  exit_time: string | null;
  exit_price: number | null;
  qty: number;
  fees: number;
  pnl: number | null;
  exit_reason: string | null;
}

export interface CandleOut {
  open_time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PriceOut {
  symbol: string;
  price: number;
  change_pct_24h: number;
  high_24h: number;
  low_24h: number;
}

export interface SignalOut {
  symbol: string;
  timeframe: string;
  rule: string;
  signal: "BUY" | "SELL" | "HOLD";
  confidence: number;
  candle_close: string;
  params: Record<string, unknown> | null;
}

export type AlertKind = "signal" | "rsi" | "price";

export interface Alert {
  id: string;
  symbol: string;
  timeframe: string;
  kind: AlertKind;
  config: Record<string, unknown>;
  note: string | null;
  enabled: boolean;
  last_fired_at: string | null;
  created_at: string;
}

export interface AlertEvent {
  id: number;
  message: string;
  symbol: string | null;
  read: boolean;
  triggered_at: string;
}

export interface ScannerRow {
  symbol: string;
  price: number | null;
  change_pct_24h: number | null;
  signals: Record<string, { signal: "BUY" | "SELL" | "HOLD"; confidence: number }>;
}

export interface PaperSummary {
  active: boolean;
  initial_capital: number;
  equity: number;
  return_pct: number;
}

export interface Strategy {
  id: string;
  name: string;
  status: string;
  mode: string;
  enabled: boolean;
  config: Record<string, unknown>;
  created_at: string;
  paper: PaperSummary | null;
}

export interface PaperPosition {
  symbol: string;
  qty: number;
  entry_price: number;
  current_price: number;
  unrealized_pnl: number;
}

export interface PaperStatus {
  active: boolean;
  initial_capital: number;
  cash: number;
  equity: number;
  return_pct: number;
  position: PaperPosition | null;
  trades: Trade[];
}

export interface TradePlan {
  symbol: string;
  timeframe: string;
  price: number;
  direction: "long" | "short" | "none";
  trend: string;
  verdict: "take" | "wait";
  confidence: number;
  verdict_reason: string;
  analysis: string;
  ai_used: boolean;
  mood: { score: number; label: string; advice: string; rsi: number };
  entry_zone: [number, number] | null;
  target_zone: [number, number] | null;
  stop: number | null;
  entry: number | null;
  risk_reward: number | null;
  position: { qty: number; notional: number; risk_amount: number; capped: boolean };
  supports: { lo: number; hi: number; mid: number; touches: number }[];
  resistances: { lo: number; hi: number; mid: number; touches: number }[];
  confluence: {
    items: { name: string; signal: "bullish" | "bearish" | "neutral"; reading: string; agree: boolean | null }[];
    agree: number;
    total: number;
    pct: number;
  };
  price_action: { structure: string; location: string; momentum: string; volume: string; note: string; range_pct: number };
  psychology: string[];
  hints: string[];
  reasons: { text: string; ok: boolean | null }[];
  warnings: string[];
}

export interface Position {
  id: string;
  symbol: string;
  direction: "long" | "short";
  leverage: number;
  entry_price: number;
  qty: number;
  margin: number;
  notional: number;
  stop: number | null;
  target: number | null;
  liquidation: number | null;
  status: "open" | "closed";
  mark_price: number;
  pnl: number;
  return_pct: number;
  exit_reason: string | null;
  opened_at: string;
  closed_at: string | null;
}

// strategy rules (position-target) — distinct from signal rules
export const STRATEGY_RULES = [
  { value: "ema_crossover", label: "EMA Crossover" },
  { value: "macd_crossover", label: "MACD Crossover" },
  { value: "rsi_reversion", label: "RSI Reversion" },
  { value: "donchian", label: "Donchian Breakout (N-day high/low)" },
  { value: "buy_and_hold", label: "Buy & Hold" },
] as const;

export const RULE_LABELS: Record<string, string> = {
  ema_crossover: "EMA Crossover",
  macd_crossover: "MACD Crossover",
  rsi: "RSI",
  donchian: "Donchian Breakout",
  volume_breakout: "Volume Breakout",
};

export const RULES = [
  { value: "ema_crossover", label: "EMA Crossover" },
  { value: "macd_crossover", label: "MACD Crossover" },
  { value: "rsi_reversion", label: "RSI Reversion" },
  { value: "donchian", label: "Donchian Breakout (N-day high/low)" },
  { value: "buy_and_hold", label: "Buy & Hold (baseline)" },
] as const;

export type RuleValue = (typeof RULES)[number]["value"];
