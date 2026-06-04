"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { Watchlist } from "@/components/Watchlist";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { useLivePrice } from "@/lib/useLivePrice";
import { Position, PriceOut, TradePlan } from "@/lib/types";

const PRICES_MS = 15_000;
const POS_MS = 10_000;
const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"];
const LEVERAGES = [1, 2, 3, 5, 10, 20];

const moodColor = (s: number) =>
  s >= 75 ? "bg-red-400" : s >= 58 ? "bg-orange-400" : s >= 43 ? "bg-neutral-400" : s >= 25 ? "bg-sky-400" : "bg-blue-400";
const f = (v: number) => v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: v >= 1 ? 2 : 5 });
const sign = (v: number) => (v >= 0 ? "text-emerald-400" : "text-red-400");

export default function PlanPage() {
  const user = useUser();
  const router = useRouter();

  const [prices, setPrices] = useState<PriceOut[]>([]);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("4h");
  const [plan, setPlan] = useState<TradePlan | null>(null);
  const [positions, setPositions] = useState<Position[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [margin, setMargin] = useState(100);
  const [leverage, setLeverage] = useState(3);
  const [dir, setDir] = useState<"long" | "short">("long");
  const [taking, setTaking] = useState(false);

  useEffect(() => { if (user === null) router.replace("/login"); }, [user, router]);

  useEffect(() => {
    if (!user) return;
    const load = () => apiFetch<PriceOut[]>("/api/v1/market/prices").then(setPrices).catch(() => {});
    load(); const id = setInterval(load, PRICES_MS); return () => clearInterval(id);
  }, [user]);

  const loadPositions = () => apiFetch<Position[]>("/api/v1/positions").then(setPositions).catch(() => {});
  useEffect(() => {
    if (!user) return;
    loadPositions(); const id = setInterval(loadPositions, POS_MS); return () => clearInterval(id);
  }, [user]);

  // real-time price for the selected coin (Binance websocket)
  const livePrice = useLivePrice(symbol);
  const lastExitCheck = useRef(0);
  useEffect(() => {
    if (livePrice == null) return;
    // instant stop/target/liquidation check on every tick (while the page is open)
    const hit = positions.some((p) => {
      if (p.status !== "open" || p.symbol !== symbol) return false;
      if (p.direction === "long")
        return (p.liquidation != null && livePrice <= p.liquidation) ||
               (p.stop != null && livePrice <= p.stop) ||
               (p.target != null && livePrice >= p.target);
      return (p.liquidation != null && livePrice >= p.liquidation) ||
             (p.stop != null && livePrice >= p.stop) ||
             (p.target != null && livePrice <= p.target);
    });
    if (hit && Date.now() - lastExitCheck.current > 1500) {
      lastExitCheck.current = Date.now();
      loadPositions(); // server closes at the trigger level, instantly
    }
  }, [livePrice, positions, symbol]);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    apiFetch<TradePlan>(`/api/v1/trade-plan?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}`)
      .then((p) => { setPlan(p); setError(null); if (p.direction !== "none") setDir(p.direction); })
      .catch((e) => { setPlan(null); setError(e instanceof Error ? e.message : "Failed to load"); })
      .finally(() => setLoading(false));
  }, [user, symbol, timeframe]);

  async function takeTrade() {
    if (!plan) return;
    setTaking(true);
    try {
      const out = await apiFetch<Position[]>("/api/v1/positions", {
        method: "POST",
        body: JSON.stringify({ symbol, direction: dir, margin, leverage, stop: plan.stop,
          target: plan.target_zone ? (plan.target_zone[0] + plan.target_zone[1]) / 2 : null,
          plan: { verdict: plan.verdict, confidence: plan.confidence } }),
      });
      setPositions(out);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not take trade"); }
    finally { setTaking(false); }
  }
  async function exit(p: Position) {
    const out = await apiFetch<Position[]>(`/api/v1/positions/${p.id}/close`, { method: "POST" });
    setPositions(out);
  }
  async function removePosition(p: Position) {
    setPositions((prev) => prev.filter((x) => x.id !== p.id)); // optimistic
    try {
      await apiFetch(`/api/v1/positions/${p.id}`, { method: "DELETE" });
    } catch {
      loadPositions();
    }
  }

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const open = positions.filter((p) => p.status === "open");
  const closed = positions.filter((p) => p.status === "closed");
  const dirBadge = (d: string) =>
    d === "long" ? "text-emerald-400 border-emerald-500/40 bg-emerald-500/10"
      : d === "short" ? "text-red-400 border-red-500/40 bg-red-500/10"
        : "text-neutral-400 border-neutral-700 bg-neutral-800/40";

  return (
    <>
      <Nav />
      <main className="w-full px-3 sm:px-5 py-4 flex flex-col h-[calc(100vh-7.5rem)] min-h-[560px]">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Trade Plan
            <InfoButton title="AI Trade Plan" text="An AI analyst weighs trend, support/resistance, indicator confluence, price action and crowd emotion to give a realistic call — LONG, SHORT or NO TRADE, and TAKE or WAIT. It shows which indicators agree/disagree, what price action says, and psychology coaching. Take the trade here in paper money with an amount and leverage, then exit and see profit. Educational only, not advice." />
          </h1>
          <div className="flex rounded-md border border-neutral-700 overflow-hidden">
            {TIMEFRAMES.map((tf) => (
              <button key={tf} onClick={() => setTimeframe(tf)} className={`px-3 py-1.5 text-sm transition ${timeframe === tf ? "bg-emerald-500 text-neutral-950" : "text-neutral-400 hover:bg-neutral-800"}`}>{tf}</button>
            ))}
          </div>
        </div>

        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[220px_minmax(0,1fr)_340px] gap-4">
          <Watchlist prices={prices} selected={symbol} onSelect={setSymbol} />

          {/* MIDDLE: analysis */}
          <section className="min-h-0 overflow-y-auto no-scrollbar rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
            {error && <p className="text-sm text-red-400 mb-2">{error}</p>}
            {loading && !plan && <p className="text-sm text-neutral-500">AI is analysing the market…</p>}

            {plan && (
              <div className="space-y-5">
                <div>
                  <div className="text-sm text-neutral-500 flex items-center gap-2">
                    <span>{plan.symbol} · {plan.timeframe}</span>
                    <span className="text-neutral-200 tabular-nums">{f(livePrice ?? plan.price)}</span>
                    {livePrice != null && (
                      <span className="inline-flex items-center gap-1 text-emerald-400 text-xs">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" /> live
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 mt-1 flex-wrap">
                    <span className={`rounded-md border px-2.5 py-1 text-sm font-bold ${dirBadge(plan.direction)}`}>
                      {plan.direction === "none" ? "NO TRADE" : plan.direction.toUpperCase()}
                    </span>
                    <span className={`rounded-md border px-2.5 py-1 text-sm font-semibold ${plan.verdict === "take" ? "text-emerald-400 border-emerald-500/40" : "text-amber-400 border-amber-500/40"}`}>
                      {plan.verdict.toUpperCase()}
                    </span>
                    <span className="text-sm text-neutral-400">confidence {plan.confidence}</span>
                    {plan.ai_used && <span className="text-[10px] uppercase tracking-wide rounded bg-violet-500/20 text-violet-300 px-1.5 py-0.5">AI</span>}
                  </div>
                  {plan.verdict_reason && (
                    <div className="mt-1.5 text-sm text-neutral-300">
                      <span className="text-neutral-500">Why {plan.verdict}:</span> {plan.verdict_reason}
                    </div>
                  )}
                  {plan.reasons?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {plan.reasons.map((r, i) => (
                        <span key={i} className={`text-xs rounded-md px-2 py-0.5 border ${
                          r.ok === true ? "border-emerald-500/40 text-emerald-400 bg-emerald-500/5"
                          : r.ok === false ? "border-red-500/40 text-red-400 bg-red-500/5"
                          : "border-neutral-700 text-neutral-400"}`}>
                          {r.ok === true ? "✓ " : r.ok === false ? "✕ " : "• "}{r.text}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-violet-500/20 bg-violet-500/5 p-4">
                  <div className="text-xs text-violet-300/80 uppercase tracking-wide mb-1">{plan.ai_used ? "AI analyst" : "Analysis"}</div>
                  <p className="text-sm text-neutral-200 leading-relaxed">{plan.analysis}</p>
                </div>

                {/* Confluence */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs text-neutral-500 uppercase tracking-wide">Indicator confluence</span>
                    <span className="text-sm font-semibold text-neutral-300">{plan.confluence.agree}/{plan.confluence.total} agree · {plan.confluence.pct}%</span>
                  </div>
                  <div className="space-y-1.5">
                    {plan.confluence.items.map((it) => {
                      const mark = it.agree === true ? "✓" : it.agree === false ? "✕" : "–";
                      const cls = it.agree === true ? "text-emerald-400" : it.agree === false ? "text-red-400" : "text-neutral-500";
                      return (
                        <div key={it.name} className="flex items-center justify-between text-sm">
                          <span className="flex items-center gap-2"><span className={`w-4 text-center font-bold ${cls}`}>{mark}</span><span className="text-neutral-300">{it.name}</span></span>
                          <span className="text-neutral-500 text-xs">{it.reading}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Price action */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="text-xs text-neutral-500 uppercase tracking-wide mb-1">Price action</div>
                  <p className="text-sm text-neutral-300 leading-relaxed">{plan.price_action.note}</p>
                </div>

                {/* Mood */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs text-neutral-500 uppercase tracking-wide">Market mood</span>
                    <span className="text-sm font-semibold text-neutral-300">{plan.mood.label} · {plan.mood.score}/100</span>
                  </div>
                  <div className="h-2 rounded-full bg-neutral-800 overflow-hidden"><div className={`h-full ${moodColor(plan.mood.score)}`} style={{ width: `${plan.mood.score}%` }} /></div>
                  <div className="flex justify-between text-[10px] text-neutral-600 mt-1"><span>Fear</span><span>Greed</span></div>
                  <p className="text-sm text-neutral-400 mt-2">{plan.mood.advice}</p>
                </div>

                {/* Levels */}
                {plan.entry_zone && plan.target_zone ? (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <Cell border={plan.direction === "long" ? "emerald" : "red"} label={plan.direction === "long" ? "🟢 Buy zone" : "🔴 Short zone"} value={`${f(plan.entry_zone[0])} – ${f(plan.entry_zone[1])}`} />
                      <Cell border="sky" label="🎯 Target" value={`${f(plan.target_zone[0])} – ${f(plan.target_zone[1])}`} />
                      <Cell border="red" label="🛑 Stop" value={plan.stop !== null ? (plan.direction === "long" ? `below ${f(plan.stop)}` : `above ${f(plan.stop)}`) : "—"} />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                      <Metric label="Entry" value={plan.entry !== null ? f(plan.entry) : "—"} />
                      <Metric label="Risk / Reward" value={plan.risk_reward !== null ? `${plan.risk_reward} : 1` : "—"} cls={plan.risk_reward !== null && plan.risk_reward >= 1.5 ? "text-emerald-400" : "text-amber-400"} />
                      <Metric label="Suggested size (1% risk)" value={`${plan.position.qty.toLocaleString("en-US", { maximumFractionDigits: 6 })}`} />
                    </div>
                  </>
                ) : (
                  <p className="text-sm text-neutral-500">No clean setup right now — the market is ranging. Better to wait for a clear trend.</p>
                )}

                {/* Take trade */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="text-sm font-medium text-neutral-300 mb-3">Take this trade <span className="text-xs text-neutral-600">(paper money)</span></div>
                  <div className="flex flex-wrap items-end gap-3">
                    <Field label="Direction">
                      <div className="flex rounded-md border border-neutral-700 overflow-hidden">
                        {(["long", "short"] as const).map((d) => (
                          <button key={d} onClick={() => setDir(d)} className={`px-3 py-2 text-sm capitalize ${dir === d ? (d === "long" ? "bg-emerald-500 text-neutral-950" : "bg-red-500 text-neutral-950") : "text-neutral-400 hover:bg-neutral-800"}`}>{d}</button>
                        ))}
                      </div>
                    </Field>
                    <Field label="Amount (USDT)">
                      <input type="number" min={10} step={10} value={margin} onChange={(e) => setMargin(+e.target.value)} className="rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm w-28 focus:border-emerald-500 outline-none" />
                    </Field>
                    <Field label="Leverage">
                      <select value={leverage} onChange={(e) => setLeverage(+e.target.value)} className="rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none">
                        {LEVERAGES.map((l) => <option key={l} value={l}>{l}x</option>)}
                      </select>
                    </Field>
                    <div className="text-xs text-neutral-500">size <span className="text-neutral-300">{f(margin * leverage)}</span> · ≈ {(plan.price ? (margin * leverage) / plan.price : 0).toLocaleString("en-US", { maximumFractionDigits: 6 })} {symbol.replace("/USDT", "")}</div>
                    <button onClick={takeTrade} disabled={taking} className="rounded-md bg-emerald-500 text-neutral-950 font-medium px-4 py-2 text-sm hover:bg-emerald-400 disabled:opacity-50">{taking ? "…" : `Take ${dir}`}</button>
                  </div>
                  {plan.verdict === "wait" && <p className="mt-2 text-xs text-amber-400">⚠️ The plan says WAIT — taking this goes against the analysis.</p>}
                </div>

                {/* Psychology */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="text-xs text-neutral-500 uppercase tracking-wide mb-2">🧠 Trader psychology</div>
                  <ul className="space-y-1.5">{plan.psychology.map((p, i) => <li key={i} className="text-sm text-neutral-300">{p}</li>)}</ul>
                </div>

                {/* Hints */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="text-xs text-neutral-500 uppercase tracking-wide mb-2">💡 Hints</div>
                  <ul className="space-y-1.5 list-disc pl-5">{plan.hints.map((h, i) => <li key={i} className="text-sm text-neutral-400">{h}</li>)}</ul>
                </div>

                {plan.warnings.length > 0 && (
                  <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 space-y-1">
                    {plan.warnings.map((w, i) => <p key={i} className="text-sm text-amber-300">⚠️ {w}</p>)}
                  </div>
                )}

                <p className="text-xs text-neutral-600">AI analysis is an educational decision aid, not financial advice. Positions are paper money with simulated leverage; isolated-margin losses are capped at your amount.</p>
              </div>
            )}
          </section>

          {/* RIGHT: positions + history */}
          <aside className="min-h-0 overflow-y-auto no-scrollbar rounded-xl border border-neutral-800 bg-neutral-900/40 p-4 space-y-4">
            <div>
              <h2 className="text-sm font-medium text-neutral-300 mb-2">Open positions ({open.length})</h2>
              {open.length > 0 && (
                <p className="text-[11px] text-neutral-600 mb-2">Auto-exits at target/stop while this page is open (checked every 10s).</p>
              )}
              {open.length === 0 ? <p className="text-sm text-neutral-500">No open positions yet. Take a trade from the plan.</p> : (
                <div className="space-y-2">
                  {open.map((p) => (
                    <div key={p.id} className="rounded-lg border border-neutral-800 bg-neutral-950/40 p-3">
                      <div className="flex items-center justify-between">
                        <span className="text-sm"><span className={`font-semibold ${p.direction === "long" ? "text-emerald-400" : "text-red-400"}`}>{p.direction.toUpperCase()} {p.leverage}x</span> <span className="text-neutral-300">{p.symbol.replace("/USDT", "")}</span></span>
                        <button onClick={() => exit(p)} className="text-xs rounded-md border border-neutral-700 px-2.5 py-1 hover:bg-neutral-800">Exit</button>
                      </div>
                      <div className="mt-1 flex items-center justify-between">
                        <span className="text-xs text-neutral-500">entry {f(p.entry_price)} · now {f(p.mark_price)}</span>
                        <span className={`text-sm font-semibold tabular-nums ${sign(p.pnl)}`}>{p.pnl >= 0 ? "+" : ""}{f(p.pnl)} <span className="text-xs">({p.return_pct >= 0 ? "+" : ""}{p.return_pct.toFixed(1)}%)</span></span>
                      </div>
                      <div className="text-[11px] text-neutral-600 mt-0.5">margin {f(p.margin)} · liq {p.liquidation ? f(p.liquidation) : "—"}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h2 className="text-sm font-medium text-neutral-300 mb-2">History ({closed.length})</h2>
              {closed.length === 0 ? <p className="text-sm text-neutral-500">No closed trades.</p> : (
                <div className="space-y-1.5">
                  {closed.map((p) => (
                    <div key={p.id} className="flex items-center justify-between rounded-lg border border-neutral-800 bg-neutral-950/40 px-3 py-2 text-sm">
                      <span>
                        <span className={p.direction === "long" ? "text-emerald-400" : "text-red-400"}>{p.direction.toUpperCase()}</span>{" "}
                        <span className="text-neutral-400">{p.symbol.replace("/USDT", "")} {p.leverage}x</span>
                        {p.exit_reason && p.exit_reason !== "manual" && (
                          <span className={`ml-1 text-[10px] uppercase ${p.exit_reason === "take_profit" ? "text-emerald-500/80" : "text-red-500/80"}`}>
                            {p.exit_reason.replace("_", " ")}
                          </span>
                        )}
                      </span>
                      <span className="flex items-center gap-2">
                        <span className={`tabular-nums font-medium ${sign(p.pnl)}`}>{p.pnl >= 0 ? "+" : ""}{f(p.pnl)} <span className="text-xs">({p.return_pct >= 0 ? "+" : ""}{p.return_pct.toFixed(0)}%)</span></span>
                        <button onClick={() => removePosition(p)} className="text-neutral-600 hover:text-red-400 transition" title="Delete from history">✕</button>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      </main>
    </>
  );
}

function Cell({ border, label, value }: { border: string; label: string; value: string }) {
  const b = border === "emerald" ? "border-emerald-500/40" : border === "sky" ? "border-sky-500/40" : "border-red-500/40";
  return <div className={`rounded-xl border ${b} bg-neutral-900/40 p-4`}><div className="text-xs text-neutral-400">{label}</div><div className="text-base font-semibold tabular-nums mt-1">{value}</div></div>;
}
function Metric({ label, value, cls = "" }: { label: string; value: string; cls?: string }) {
  return <div className="rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3"><div className="text-xs text-neutral-500">{label}</div><div className={`text-base font-semibold ${cls}`}>{value}</div></div>;
}
function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="flex flex-col gap-1"><span className="text-xs text-neutral-500">{label}</span>{children}</label>;
}
