"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { Nav } from "@/components/Nav";
import { EquityChart } from "@/components/EquityChart";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { pct, num, money, date, signClass } from "@/lib/format";
import { BacktestDetail, Trade } from "@/lib/types";

export default function BacktestPage() {
  const user = useUser();
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;

  const [detail, setDetail] = useState<BacktestDetail | null>(null);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    if (!user || !id) return;
    (async () => {
      try {
        const [d, t] = await Promise.all([
          apiFetch<BacktestDetail>(`/api/v1/backtests/${id}`),
          apiFetch<Trade[]>(`/api/v1/backtests/${id}/trades`),
        ]);
        setDetail(d);
        setTrades(t);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load");
      }
    })();
  }, [user, id]);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const m = detail?.metrics;
  const startCapital = (detail?.config?.start_capital as number) ?? undefined;

  return (
    <>
      <Nav />
      <main className="mx-auto max-w-5xl px-4 py-8 space-y-6">
        <div className="flex items-center justify-between">
          <Link href="/dashboard" className="text-sm text-neutral-400 hover:text-neutral-200">
            ← Back to dashboard
          </Link>
          {detail && (
            <button
              onClick={async () => {
                await apiFetch(`/api/v1/backtests/${id}`, { method: "DELETE" });
                router.push("/dashboard");
              }}
              className="text-sm rounded-md border border-neutral-700 px-3 py-1.5 text-neutral-400 hover:text-red-400 hover:border-red-500/40 transition"
            >
              Delete backtest
            </button>
          )}
        </div>

        {error && <p className="text-sm text-red-400">{error}</p>}
        {!detail && !error && <p className="text-sm text-neutral-500">Loading…</p>}

        {detail && (
          <>
            <div>
              <h1 className="text-xl font-semibold flex items-center gap-2">
                {detail.symbol}{" "}
                <span className="text-neutral-500 font-normal">· {detail.rule}</span>
                <InfoButton
                  title="Reading these metrics"
                  text="Total return / CAGR = how much (and annualised) your capital grew. Sharpe = risk-adjusted return. Max drawdown = worst dip. Win rate = % of trades that profited; Profit factor = gross wins ÷ gross losses (>1 is profitable). Trend strategies often have a low win rate but high profit factor — a few big winners carry many small losers."
                />
              </h1>
              <p className="text-sm text-neutral-500">
                {String(detail.config?.timeframe ?? "")} ·{" "}
                <span className={detail.config?.direction === "short" ? "text-red-400" : detail.config?.direction === "both" ? "text-sky-400" : "text-emerald-400"}>
                  {String(detail.config?.direction ?? "long")}
                </span>
                {Number(detail.config?.leverage ?? 1) > 1 ? ` · ${detail.config?.leverage}x` : ""}
                {" · "}{JSON.stringify(detail.config?.params ?? {})} · run {date(detail.created_at)}
              </p>
            </div>

            {/* AI review */}
            {m?.ai_review && (
              <div className="rounded-xl border border-violet-500/20 bg-violet-500/5 p-4">
                <div className="text-xs text-violet-300/80 uppercase tracking-wide mb-1">AI review</div>
                <p className="text-sm text-neutral-200 leading-relaxed">{m.ai_review}</p>
              </div>
            )}

            {/* high trade-count / fee warning */}
            {m && (m.num_trades > 100 || (m.fee_drag_pct ?? 0) > 25) && (
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm text-amber-300">
                ⚠️ Warning: {m.num_trades} trades generated{m.fee_drag_pct != null ? ` (fees ate ${m.fee_drag_pct.toFixed(0)}% of starting capital)` : ""}.
                A high trade count can significantly hurt real performance through fees and slippage — favour fewer, higher-quality trades.
              </div>
            )}

            {/* vs Buy & Hold */}
            {m?.benchmark_return_pct !== undefined && m?.benchmark_return_pct !== null && (
              <div className="rounded-xl border border-neutral-800 bg-neutral-900/40 px-4 py-3 flex flex-wrap items-center gap-x-6 gap-y-1">
                <span className="text-sm text-neutral-400">Strategy <span className={`font-semibold ${signClass(m?.total_return_pct)}`}>{pct(m?.total_return_pct)}</span></span>
                <span className="text-sm text-neutral-400">Buy &amp; Hold <span className={`font-semibold ${signClass(m?.benchmark_return_pct)}`}>{pct(m?.benchmark_return_pct)}</span></span>
                <span className={`text-sm font-semibold ${m?.beats_buy_hold ? "text-emerald-400" : "text-amber-400"}`}>
                  {m?.beats_buy_hold ? "✓ Beats holding" : "✕ Worse than holding"}
                </span>
              </div>
            )}

            {/* Metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <Metric label="Total return" value={pct(m?.total_return_pct)} cls={signClass(m?.total_return_pct)} />
              <Metric label="CAGR" value={pct(m?.cagr_pct)} cls={signClass(m?.cagr_pct)} />
              <Metric label="Sharpe" value={num(m?.sharpe)} />
              <Metric label="Max drawdown" value={pct(m?.max_drawdown_pct)} cls="text-red-400" />
              <Metric label="Win rate" value={pct(m?.win_rate_pct)} />
              <Metric label="Profit factor" value={num(m?.profit_factor)} />
              <Metric label="Trades" value={String(m?.num_trades ?? "—")} />
              <Metric label="Time in market" value={pct(m?.time_in_market_pct, 0)} />
            </div>

            {/* Intraday / risk metrics */}
            {m?.trades_per_day !== undefined && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <Metric label="Trades / day" value={num(m?.trades_per_day)} />
                <Metric label="Avg hold" value={m?.avg_hold_hours != null ? `${num(m?.avg_hold_hours, 1)}h` : "—"} />
                <Metric label="Expectancy / trade" value={money(m?.expectancy)} cls={signClass(m?.expectancy)} />
                <Metric label="Max consec. losses" value={String(m?.max_consecutive_losses ?? "—")} cls="text-amber-400" />
                <Metric label="Avg win" value={money(m?.avg_win)} cls="text-emerald-400" />
                <Metric label="Avg loss" value={money(m?.avg_loss)} cls="text-red-400" />
                <Metric label="Total fees" value={money(m?.total_fees)} cls="text-red-400" />
                <Metric label="Fee drag" value={pct(m?.fee_drag_pct)} cls="text-red-400" />
              </div>
            )}

            {/* Equity curve */}
            <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
              <h2 className="text-sm font-medium text-neutral-300 mb-3 flex items-center gap-2">
                Equity curve
                <InfoButton
                  title="Equity curve"
                  text="Your simulated account value over time. The dashed line is your starting capital — above it means profit. Flat stretches are when the strategy was in cash (no position). Net of trading fees and slippage."
                />
              </h2>
              <EquityChart points={detail.equity_curve} startCapital={startCapital} benchmark={m?.benchmark_curve} />
              <p className="text-xs text-neutral-600 mt-2">
                Solid = strategy · grey dashed = Buy &amp; Hold · flat dashed = starting capital.
                Net of {String(detail.config?.fee_bps ?? "?")}bps fees + {String(detail.config?.slippage_bps ?? "?")}bps slippage per side.
              </p>
            </section>

            {/* Trades */}
            <section>
              <h2 className="text-sm font-medium text-neutral-300 mb-3 flex items-center gap-2">
                Trades <span className="text-neutral-600">({trades.length})</span>
                <InfoButton
                  title="Trade ledger"
                  text="Every round trip the strategy took: when it entered and exited, the prices, position size, fees, and the resulting profit/loss. Green P&L = winner, red = loser. The sum of all P&L equals the backtest's net profit."
                />
              </h2>
              <div className="overflow-x-auto rounded-xl border border-neutral-800">
                <table className="w-full text-sm">
                  <thead className="text-neutral-400 border-b border-neutral-800 text-left">
                    <tr>
                      <Th>Side</Th><Th>Entry</Th><Th>Entry px</Th><Th>Exit</Th><Th>Exit px</Th>
                      <Th>Qty</Th><Th>Fees</Th><Th>P&amp;L</Th><Th>Reason</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {trades.map((t, i) => (
                      <tr key={i} className="border-b border-neutral-900">
                        <Td className={t.side === "sell" ? "text-red-400" : "text-emerald-400"}>{t.side === "sell" ? "SHORT" : "LONG"}</Td>
                        <Td className="text-neutral-400">{date(t.entry_time)}</Td>
                        <Td>{money(t.entry_price)}</Td>
                        <Td className="text-neutral-400">{date(t.exit_time)}</Td>
                        <Td>{t.exit_price !== null ? money(t.exit_price) : "—"}</Td>
                        <Td>{num(t.qty, 4)}</Td>
                        <Td className="text-neutral-500">{money(t.fees)}</Td>
                        <Td className={signClass(t.pnl)}>{money(t.pnl)}</Td>
                        <Td className={
                          t.exit_reason === "stop_loss" ? "text-red-400" :
                          t.exit_reason === "take_profit" ? "text-emerald-400" : "text-neutral-500"
                        }>{(t.exit_reason ?? "—").replace("_", " ")}</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </main>
    </>
  );
}

function Metric({ label, value, cls = "" }: { label: string; value: string; cls?: string }) {
  return (
    <div className="rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className={`text-lg font-semibold ${cls}`}>{value}</div>
    </div>
  );
}
const Th = ({ children }: { children: React.ReactNode }) => <th className="px-4 py-2 font-medium">{children}</th>;
const Td = ({ children, className = "" }: { children: React.ReactNode; className?: string }) => <td className={`px-4 py-2 ${className}`}>{children}</td>;
