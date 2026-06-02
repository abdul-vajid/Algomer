"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { Watchlist } from "@/components/Watchlist";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { PriceOut, TradePlan } from "@/lib/types";

const PRICES_MS = 15_000;
const TIMEFRAMES = ["15m", "1h", "4h", "1d"];

const moodColor = (s: number) =>
  s >= 75 ? "bg-red-400" : s >= 58 ? "bg-orange-400" : s >= 43 ? "bg-neutral-400" : s >= 25 ? "bg-sky-400" : "bg-blue-400";
const moodText = (s: number) =>
  s >= 75 ? "text-red-400" : s >= 58 ? "text-orange-400" : s >= 43 ? "text-neutral-300" : s >= 25 ? "text-sky-400" : "text-blue-400";

export default function PlanPage() {
  const user = useUser();
  const router = useRouter();

  const [prices, setPrices] = useState<PriceOut[]>([]);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1h");
  const [plan, setPlan] = useState<TradePlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    if (!user) return;
    const load = () => apiFetch<PriceOut[]>("/api/v1/market/prices").then(setPrices).catch(() => {});
    load();
    const id = setInterval(load, PRICES_MS);
    return () => clearInterval(id);
  }, [user]);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    apiFetch<TradePlan>(`/api/v1/trade-plan?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}`)
      .then((p) => { setPlan(p); setError(null); })
      .catch((e) => { setPlan(null); setError(e instanceof Error ? e.message : "Failed to load"); })
      .finally(() => setLoading(false));
  }, [user, symbol, timeframe]);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const f = (v: number) => v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: v >= 1 ? 2 : 5 });

  return (
    <>
      <Nav />
      <main className="w-full px-3 sm:px-5 py-4 flex flex-col h-[calc(100vh-7.5rem)] min-h-[520px]">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Trade Plan
            <InfoButton
              title="What is a Trade Plan?"
              text="A beginner-friendly plan instead of raw indicators: where to buy (support), where to take profit (resistance), where to get out (stop), the risk/reward, and how much to buy so a loss is only ~1% of your capital. Plus a Fear/Greed mood read from price action. Levels come from where price actually reacted before (crowd psychology). Educational only — not advice; levels break."
            />
          </h1>
          <div className="flex rounded-md border border-neutral-700 overflow-hidden">
            {TIMEFRAMES.map((tf) => (
              <button key={tf} onClick={() => setTimeframe(tf)}
                className={`px-3 py-1.5 text-sm transition ${timeframe === tf ? "bg-emerald-500 text-neutral-950" : "text-neutral-400 hover:bg-neutral-800"}`}>
                {tf}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[240px_minmax(0,1fr)] gap-4">
          <Watchlist prices={prices} selected={symbol} onSelect={setSymbol} />

          <section className="min-h-0 overflow-y-auto no-scrollbar rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
            {error && <p className="text-sm text-red-400">{error}</p>}
            {loading && !plan && <p className="text-sm text-neutral-500">Building plan…</p>}

            {plan && (
              <div className="space-y-5 max-w-3xl">
                <div className="flex items-end justify-between gap-3">
                  <div>
                    <div className="text-sm text-neutral-500">{plan.symbol} · {plan.timeframe}</div>
                    <div className="text-2xl font-semibold tabular-nums">{f(plan.price)}</div>
                  </div>
                </div>

                {/* Mood */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs text-neutral-500 uppercase tracking-wide">Market mood</span>
                    <span className={`text-sm font-semibold ${moodText(plan.mood.score)}`}>
                      {plan.mood.label} · {plan.mood.score}/100
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-neutral-800 overflow-hidden">
                    <div className={`h-full ${moodColor(plan.mood.score)}`} style={{ width: `${plan.mood.score}%` }} />
                  </div>
                  <div className="flex justify-between text-[10px] text-neutral-600 mt-1"><span>Fear</span><span>Greed</span></div>
                  <p className="text-sm text-neutral-300 mt-2">{plan.mood.advice}</p>
                </div>

                {/* Plan zones */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <PlanCell color="emerald" label="🟢 Buy zone" value={`${f(plan.buy_zone[0])} – ${f(plan.buy_zone[1])}`} />
                  <PlanCell color="sky" label="🎯 Target" value={`${f(plan.target_zone[0])} – ${f(plan.target_zone[1])}`} />
                  <PlanCell color="red" label="🛑 Stop loss" value={plan.stop !== null ? `below ${f(plan.stop)}` : "—"} />
                </div>

                {/* R:R + sizing */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <Metric label="Entry" value={f(plan.entry)} />
                  <Metric label="Risk / Reward" value={plan.risk_reward !== null ? `${plan.risk_reward} : 1` : "—"}
                    cls={plan.risk_reward !== null && plan.risk_reward >= 1.5 ? "text-emerald-400" : "text-amber-400"} />
                  <Metric label="Buy size (1% risk)" value={`${plan.position.qty.toLocaleString("en-US", { maximumFractionDigits: 6 })}`} />
                  <Metric label="Notional" value={f(plan.position.notional)} />
                </div>

                {/* Rationale */}
                <div className="rounded-xl border border-neutral-800 p-4">
                  <div className="text-xs text-neutral-500 uppercase tracking-wide mb-1">Why</div>
                  <p className="text-sm text-neutral-300 leading-relaxed">{plan.rationale}</p>
                </div>

                {plan.warnings.length > 0 && (
                  <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 space-y-1">
                    {plan.warnings.map((w, i) => <p key={i} className="text-sm text-amber-300">⚠️ {w}</p>)}
                  </div>
                )}

                {/* Levels */}
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <div className="text-xs text-neutral-500 mb-1">Support below</div>
                    {plan.supports.length ? plan.supports.map((z, i) => (
                      <div key={i} className="text-neutral-400 tabular-nums">{f(z.lo)}–{f(z.hi)} <span className="text-neutral-600">· {z.touches}×</span></div>
                    )) : <div className="text-neutral-600">none nearby</div>}
                  </div>
                  <div>
                    <div className="text-xs text-neutral-500 mb-1">Resistance above</div>
                    {plan.resistances.length ? plan.resistances.map((z, i) => (
                      <div key={i} className="text-neutral-400 tabular-nums">{f(z.lo)}–{f(z.hi)} <span className="text-neutral-600">· {z.touches}×</span></div>
                    )) : <div className="text-neutral-600">none nearby</div>}
                  </div>
                </div>

                <p className="text-xs text-neutral-600">
                  Educational decision aid, not financial advice. Support/resistance work because of crowd
                  psychology, but levels break and moods persist. The value is the process — plan your entry,
                  stop, target and size before you trade.
                </p>
              </div>
            )}
          </section>
        </div>
      </main>
    </>
  );
}

function PlanCell({ color, label, value }: { color: string; label: string; value: string }) {
  const border = color === "emerald" ? "border-emerald-500/40" : color === "sky" ? "border-sky-500/40" : "border-red-500/40";
  return (
    <div className={`rounded-xl border ${border} bg-neutral-900/40 p-4`}>
      <div className="text-xs text-neutral-400">{label}</div>
      <div className="text-base font-semibold tabular-nums mt-1">{value}</div>
    </div>
  );
}
function Metric({ label, value, cls = "" }: { label: string; value: string; cls?: string }) {
  return (
    <div className="rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className={`text-base font-semibold ${cls}`}>{value}</div>
    </div>
  );
}
