"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { pct, num, date, signClass } from "@/lib/format";
import {
  BacktestDetail,
  BacktestSummary,
  OptimizeResult,
  RULES,
  RuleValue,
  SymbolOut,
} from "@/lib/types";

export default function DashboardPage() {
  const user = useUser();
  const router = useRouter();

  const [symbols, setSymbols] = useState<SymbolOut[]>([]);
  const [runs, setRuns] = useState<BacktestSummary[]>([]);
  const [loading, setLoading] = useState(true);

  // form state
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1d");
  const [lookback, setLookback] = useState(0); // 0 = default window
  const [rule, setRule] = useState<RuleValue>("ema_crossover");
  const [fast, setFast] = useState(9);
  const [slow, setSlow] = useState(21);
  const [signal, setSignal] = useState(9);
  const [period, setPeriod] = useState(14);
  const [dEntry, setDEntry] = useState(20);
  const [dExit, setDExit] = useState(10);
  const [capital, setCapital] = useState(10000);
  const [slPct, setSlPct] = useState(0);
  const [tpPct, setTpPct] = useState(0);
  const [direction, setDirection] = useState<"long" | "short" | "both">("long");
  const [leverage, setLeverage] = useState(1);
  const [optimizing, setOptimizing] = useState(false);
  const [optResults, setOptResults] = useState<OptimizeResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  const loadRuns = useCallback(async () => {
    const list = await apiFetch<BacktestSummary[]>("/api/v1/backtests");
    setRuns(list);
  }, []);

  async function deleteRun(id: string) {
    setRuns((prev) => prev.filter((r) => r.id !== id)); // optimistic
    try {
      await apiFetch(`/api/v1/backtests/${id}`, { method: "DELETE" });
    } catch {
      loadRuns(); // restore on failure
    }
  }

  useEffect(() => {
    if (!user) return;
    (async () => {
      try {
        const [syms] = await Promise.all([
          apiFetch<SymbolOut[]>("/api/v1/market/symbols"),
          loadRuns(),
        ]);
        setSymbols(syms);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load");
      } finally {
        setLoading(false);
      }
    })();
  }, [user, loadRuns]);

  function params(): Record<string, number> {
    if (rule === "ema_crossover") return { fast, slow };
    if (rule === "macd_crossover") return { fast, slow, signal };
    if (rule === "rsi_reversion") return { period };
    if (rule === "donchian") return { entry: dEntry, exit: dExit };
    return {};
  }

  function payload() {
    return {
      symbol, timeframe, rule, params: params(), start_capital: capital,
      lookback_days: lookback, sl_pct: slPct, tp_pct: tpPct, direction, leverage,
    };
  }

  async function runBacktest(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const detail = await apiFetch<BacktestDetail>("/api/v1/backtests", {
        method: "POST",
        body: JSON.stringify(payload()),
      });
      await loadRuns();
      router.push(`/backtests/${detail.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Backtest failed");
    } finally {
      setRunning(false);
    }
  }

  async function runOptimize() {
    setOptimizing(true);
    setError(null);
    setOptResults(null);
    try {
      const res = await apiFetch<OptimizeResult>("/api/v1/backtests/optimize", {
        method: "POST",
        body: JSON.stringify(payload()),
      });
      setOptResults(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Optimize failed");
    } finally {
      setOptimizing(false);
    }
  }

  if (!user) {
    return <div className="py-32 text-center text-neutral-500">Loading…</div>;
  }

  const inputCls =
    "rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none";

  return (
    <>
      <Nav />
      <main className="mx-auto max-w-5xl px-4 py-8 space-y-8">
        {/* New backtest */}
        <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
          <h2 className="text-sm font-medium text-neutral-300 mb-4 flex items-center gap-2">
            New backtest
            <InfoButton
              title="How backtesting works"
              text="Pick a symbol, timeframe (5m–1d for intraday or swing), period, and strategy, then 'Run backtest'. Algomer replays the rule over real candles — buying/selling on its signals, charging realistic fees + slippage — and shows how your capital would have grown vs simply holding. It's a what-if on history, not a live trade."
            />
          </h2>
          <form onSubmit={runBacktest} className="flex flex-wrap items-end gap-3">
            <Field label="Symbol">
              <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className={inputCls}>
                {symbols.map((s) => (
                  <option key={s.canonical} value={s.canonical}>{s.canonical}</option>
                ))}
              </select>
            </Field>

            <Field label="Timeframe">
              <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)} className={inputCls}>
                {["5m", "15m", "1h", "4h", "1d"].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </Field>

            <Field label="Period">
              <select value={lookback} onChange={(e) => setLookback(+e.target.value)} className={inputCls}>
                <option value={0}>Max</option>
                <option value={7}>7 days</option>
                <option value={30}>30 days</option>
                <option value={90}>90 days</option>
                <option value={180}>180 days</option>
              </select>
            </Field>

            <Field label="Strategy">
              <select
                value={rule}
                onChange={(e) => setRule(e.target.value as RuleValue)}
                className={inputCls}
              >
                {RULES.map((r) => (
                  <option key={r.value} value={r.value}>{r.label}</option>
                ))}
              </select>
            </Field>

            {(rule === "ema_crossover" || rule === "macd_crossover") && (
              <>
                <Field label="Fast">
                  <input type="number" min={2} value={fast} onChange={(e) => setFast(+e.target.value)} className={`${inputCls} w-20`} />
                </Field>
                <Field label="Slow">
                  <input type="number" min={3} value={slow} onChange={(e) => setSlow(+e.target.value)} className={`${inputCls} w-20`} />
                </Field>
              </>
            )}
            {rule === "macd_crossover" && (
              <Field label="Signal">
                <input type="number" min={2} value={signal} onChange={(e) => setSignal(+e.target.value)} className={`${inputCls} w-20`} />
              </Field>
            )}
            {rule === "donchian" && (
              <>
                <Field label="Entry period">
                  <input type="number" min={2} value={dEntry} onChange={(e) => setDEntry(+e.target.value)} className={`${inputCls} w-24`} title="buy on a break above this many bars' high" />
                </Field>
                <Field label="Exit period">
                  <input type="number" min={2} value={dExit} onChange={(e) => setDExit(+e.target.value)} className={`${inputCls} w-24`} title="exit on a break below this many bars' low" />
                </Field>
              </>
            )}
            {rule === "rsi_reversion" && (
              <Field label="Period">
                <input type="number" min={2} value={period} onChange={(e) => setPeriod(+e.target.value)} className={`${inputCls} w-20`} />
              </Field>
            )}

            <Field label="Capital (USDT)">
              <input type="number" min={100} step={100} value={capital} onChange={(e) => setCapital(+e.target.value)} className={`${inputCls} w-28`} />
            </Field>

            <Field label="Direction">
              <select value={direction} onChange={(e) => setDirection(e.target.value as "long" | "short" | "both")} className={inputCls}>
                <option value="long">Long</option>
                <option value="short">Short</option>
                <option value="both">Both</option>
              </select>
            </Field>
            <Field label="Leverage">
              <select value={leverage} onChange={(e) => setLeverage(+e.target.value)} className={inputCls}>
                {[1, 2, 3, 5, 10].map((l) => <option key={l} value={l}>{l}x</option>)}
              </select>
            </Field>
            <Field label="Stop %">
              <input type="number" min={0} step={0.5} value={slPct} onChange={(e) => setSlPct(+e.target.value)} className={`${inputCls} w-20`} title="0 = off" />
            </Field>
            <Field label="Take %">
              <input type="number" min={0} step={0.5} value={tpPct} onChange={(e) => setTpPct(+e.target.value)} className={`${inputCls} w-20`} title="0 = off" />
            </Field>

            <button
              type="submit"
              disabled={running}
              className="rounded-md bg-emerald-500 text-neutral-950 font-medium px-4 py-2 text-sm hover:bg-emerald-400 transition disabled:opacity-50"
            >
              {running ? "Running…" : "Run backtest"}
            </button>
            <button
              type="button"
              onClick={runOptimize}
              disabled={optimizing}
              className="rounded-md border border-neutral-700 px-4 py-2 text-sm hover:bg-neutral-800 transition disabled:opacity-50"
              title="Sweep this rule's parameters and rank them"
            >
              {optimizing ? "Optimizing…" : "Optimize"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

          {optResults && (
            <div className="mt-4 rounded-lg border border-neutral-800 bg-neutral-950/40 p-4">
              <div className="text-sm font-medium text-neutral-300 mb-2">
                Optimizer — {optResults.results.length} backtests of {rule}, ranked by Sharpe
              </div>
              <div className="overflow-y-auto no-scrollbar max-h-80 rounded-md border border-neutral-800">
                <table className="w-full text-sm">
                  <thead className="text-neutral-400 border-b border-neutral-800 text-left sticky top-0 bg-neutral-950/95">
                    <tr><Th>#</Th><Th>Params</Th><Th>Return</Th><Th>Sharpe</Th><Th>Max DD</Th><Th>Win %</Th><Th>Trades</Th></tr>
                  </thead>
                  <tbody>
                    {optResults.results.map((r, i) => (
                      <tr key={i} className={`border-b border-neutral-900 ${i === 0 ? "bg-emerald-500/5" : ""}`}>
                        <Td className="text-neutral-600">{i + 1}</Td>
                        <Td className="text-neutral-300">{Object.entries(r.params).map(([k, v]) => `${k} ${v}`).join(", ") || "—"}</Td>
                        <Td className={signClass(r.return_pct)}>{pct(r.return_pct)}</Td>
                        <Td>{num(r.sharpe)}</Td>
                        <Td className="text-red-400">{pct(r.max_drawdown_pct)}</Td>
                        <Td>{pct(r.win_rate_pct)}</Td>
                        <Td>{r.num_trades}</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-xs text-amber-400/90">⚠️ {optResults.warning}</p>
            </div>
          )}
        </section>

        {/* Runs */}
        <section>
          <h2 className="text-sm font-medium text-neutral-300 mb-3 flex items-center gap-2">
            Your backtests
            <InfoButton
              title="Reading the table"
              text="Return = total % gain over the period. Sharpe = risk-adjusted return (higher is a smoother ride). Max DD = worst peak-to-valley drop. Trades = number of round trips. Click any row to open its equity curve and trade ledger. Tip: compare against the 'Buy & Hold' strategy."
            />
          </h2>
          {loading ? (
            <p className="text-sm text-neutral-500">Loading…</p>
          ) : runs.length === 0 ? (
            <p className="text-sm text-neutral-500">No backtests yet — run one above.</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-neutral-800">
              <table className="w-full text-sm">
                <thead className="text-neutral-400 border-b border-neutral-800">
                  <tr className="text-left">
                    <Th>Symbol</Th><Th>Strategy</Th><Th>Return</Th><Th>Sharpe</Th>
                    <Th>Max DD</Th><Th>Trades</Th><Th>Date</Th><Th></Th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => router.push(`/backtests/${r.id}`)}
                      className="border-b border-neutral-900 hover:bg-neutral-900/60 cursor-pointer"
                    >
                      <Td className="font-medium">{r.symbol}</Td>
                      <Td className="text-neutral-400">{r.rule}</Td>
                      <Td className={signClass(r.metrics?.total_return_pct)}>{pct(r.metrics?.total_return_pct)}</Td>
                      <Td>{num(r.metrics?.sharpe)}</Td>
                      <Td className="text-red-400">{pct(r.metrics?.max_drawdown_pct)}</Td>
                      <Td>{r.metrics?.num_trades ?? "—"}</Td>
                      <Td className="text-neutral-500">{date(r.created_at)}</Td>
                      <Td>
                        <button
                          onClick={(e) => { e.stopPropagation(); deleteRun(r.id); }}
                          className="text-neutral-600 hover:text-red-400 transition"
                          title="Delete backtest"
                        >
                          ✕
                        </button>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-xs text-neutral-600">
            Tip: compare each strategy against Buy &amp; Hold — beating it on
            risk-adjusted return (Sharpe, drawdown) matters more than raw return.
          </p>
        </section>
      </main>
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-neutral-500">{label}</span>
      {children}
    </label>
  );
}
const Th = ({ children }: { children?: React.ReactNode }) => <th className="px-4 py-2 font-medium">{children}</th>;
const Td = ({ children, className = "" }: { children: React.ReactNode; className?: string }) => <td className={`px-4 py-3 ${className}`}>{children}</td>;
