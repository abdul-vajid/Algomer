"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { Watchlist } from "@/components/Watchlist";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { date } from "@/lib/format";
import { PriceOut, RULE_LABELS, SignalOut } from "@/lib/types";

const PRICES_MS = 12_000;

const SIGNAL_STYLE: Record<string, string> = {
  BUY: "text-emerald-400 border-emerald-500/40 bg-emerald-500/10",
  SELL: "text-red-400 border-red-500/40 bg-red-500/10",
  HOLD: "text-neutral-400 border-neutral-700 bg-neutral-800/40",
};

export default function SignalsPage() {
  const user = useUser();
  const router = useRouter();

  const [prices, setPrices] = useState<PriceOut[]>([]);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [latest, setLatest] = useState<SignalOut[]>([]);
  const [history, setHistory] = useState<SignalOut[]>([]);
  const [error, setError] = useState<string | null>(null);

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
    Promise.all([
      apiFetch<SignalOut[]>(`/api/v1/signals/latest?symbol=${encodeURIComponent(symbol)}`),
      apiFetch<SignalOut[]>(`/api/v1/signals?symbol=${encodeURIComponent(symbol)}&limit=50`),
    ])
      .then(([l, h]) => {
        setLatest(l);
        setHistory(h);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, [user, symbol]);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const current = prices.find((p) => p.symbol === symbol);
  const up = (current?.change_pct_24h ?? 0) >= 0;
  const fmtPrice = (v: number) =>
    v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: v >= 1 ? 2 : 5 });

  return (
    <>
      <Nav />
      <main className="w-full px-3 sm:px-5 py-4 flex flex-col h-[calc(100vh-7.5rem)] min-h-[520px]">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Signals
            <InfoButton
              title="What are signals?"
              text="Each rule (EMA, MACD, RSI, Volume) reads the latest closed daily candle and gives its current stance: BUY, SELL, or HOLD. Confidence (0–100) is how strongly the rule leans that way — a conviction score, NOT a probability of profit. Indicators, not advice."
            />
          </h1>
        </div>

        {error && <p className="text-sm text-red-400 mb-2 shrink-0">{error}</p>}

        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[240px_minmax(0,1fr)] gap-4">
          {/* Left: shared watchlist */}
          <Watchlist prices={prices} selected={symbol} onSelect={setSymbol} />

          {/* Right: signals for the selected coin */}
          <section className="flex flex-col min-h-0 rounded-xl border border-neutral-800 bg-neutral-900/40 p-4 overflow-y-auto no-scrollbar">
            <div className="flex items-end gap-3 mb-4 shrink-0">
              <div>
                <div className="text-sm text-neutral-500">{symbol}</div>
                <div className="text-2xl font-semibold tabular-nums">{current ? fmtPrice(current.price) : "—"}</div>
              </div>
              {current && (
                <div className={`pb-1 text-sm font-medium ${up ? "text-emerald-400" : "text-red-400"}`}>
                  {up ? "▲" : "▼"} {Math.abs(current.change_pct_24h).toFixed(2)}% <span className="text-neutral-500">24h</span>
                </div>
              )}
            </div>

            {/* Current stance per rule */}
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mb-6">
              {latest.length === 0 && (
                <p className="text-sm text-neutral-500 col-span-full">No signals yet for {symbol}.</p>
              )}
              {latest.map((s) => (
                <div key={s.rule} className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-4">
                  <div className="text-xs text-neutral-500">{RULE_LABELS[s.rule] ?? s.rule}</div>
                  <div className="mt-2 flex items-center justify-between">
                    <span className={`rounded-md border px-2.5 py-1 text-sm font-semibold ${SIGNAL_STYLE[s.signal]}`}>
                      {s.signal}
                    </span>
                    <span className="text-xs text-neutral-500">{date(s.candle_close)}</span>
                  </div>
                  <div className="mt-3">
                    <div className="flex justify-between text-xs text-neutral-500 mb-1">
                      <span>Confidence</span>
                      <span>{s.confidence}</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-neutral-800 overflow-hidden">
                      <div
                        className={
                          s.signal === "SELL" ? "h-full bg-red-400" : s.signal === "BUY" ? "h-full bg-emerald-400" : "h-full bg-neutral-600"
                        }
                        style={{ width: `${s.confidence}%` }}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Recent history */}
            <h2 className="text-sm font-medium text-neutral-300 mb-3 shrink-0">Recent signals</h2>
            <div className="rounded-xl border border-neutral-800 overflow-hidden">
              <table className="w-full text-sm">
                <thead className="text-neutral-400 border-b border-neutral-800 text-left">
                  <tr>
                    <th className="px-4 py-2 font-medium">Date</th>
                    <th className="px-4 py-2 font-medium">Rule</th>
                    <th className="px-4 py-2 font-medium">Signal</th>
                    <th className="px-4 py-2 font-medium">Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((s, i) => (
                    <tr key={i} className="border-b border-neutral-900">
                      <td className="px-4 py-2 text-neutral-400">{date(s.candle_close)}</td>
                      <td className="px-4 py-2 text-neutral-400">{RULE_LABELS[s.rule] ?? s.rule}</td>
                      <td className="px-4 py-2">
                        <span
                          className={
                            s.signal === "BUY" ? "text-emerald-400" : s.signal === "SELL" ? "text-red-400" : "text-neutral-400"
                          }
                        >
                          {s.signal}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-neutral-400">{s.confidence}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="mt-3 text-xs text-neutral-600 shrink-0">
              Signals are rule-based readings on closed daily candles. Confidence is a deterministic conviction score,
              not a probability of profit.
            </p>
          </section>
        </div>
      </main>
    </>
  );
}
