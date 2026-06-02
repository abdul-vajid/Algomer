"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { date } from "@/lib/format";
import { RULE_LABELS, SignalOut, SymbolOut } from "@/lib/types";

const SIGNAL_STYLE: Record<string, string> = {
  BUY: "text-emerald-400 border-emerald-500/40 bg-emerald-500/10",
  SELL: "text-red-400 border-red-500/40 bg-red-500/10",
  HOLD: "text-neutral-400 border-neutral-700 bg-neutral-800/40",
};

export default function SignalsPage() {
  const user = useUser();
  const router = useRouter();

  const [symbols, setSymbols] = useState<SymbolOut[]>([]);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [latest, setLatest] = useState<SignalOut[]>([]);
  const [history, setHistory] = useState<SignalOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    if (!user) return;
    apiFetch<SymbolOut[]>("/api/v1/market/symbols")
      .then(setSymbols)
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    Promise.all([
      apiFetch<SignalOut[]>(`/api/v1/signals/latest?symbol=${encodeURIComponent(symbol)}`),
      apiFetch<SignalOut[]>(`/api/v1/signals?symbol=${encodeURIComponent(symbol)}&limit=40`),
    ])
      .then(([l, h]) => {
        setLatest(l);
        setHistory(h);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [user, symbol]);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  return (
    <>
      <Nav />
      <main className="mx-auto max-w-5xl px-4 py-8 space-y-8">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Signals
            <InfoButton
              title="What are signals?"
              text="Each rule (EMA, MACD, RSI, Volume) reads the latest closed daily candle and gives its current stance: BUY, SELL, or HOLD. Confidence (0–100) is how strongly the rule leans that way — it is a conviction score, NOT a probability of profit. These are indicators, not advice."
            />
          </h1>
          <select
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            className="rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none"
          >
            {symbols.map((s) => (
              <option key={s.canonical} value={s.canonical}>{s.canonical}</option>
            ))}
          </select>
        </div>

        {error && <p className="text-sm text-red-400">{error}</p>}

        {/* Current stance per rule */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {latest.length === 0 && !loading && (
            <p className="text-sm text-neutral-500 col-span-full">
              No signals yet for {symbol}. Generate them on the backend.
            </p>
          )}
          {latest.map((s) => (
            <div key={s.rule} className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-4">
              <div className="text-xs text-neutral-500">{RULE_LABELS[s.rule] ?? s.rule}</div>
              <div className="mt-2 flex items-center justify-between">
                <span className={`rounded-md border px-2.5 py-1 text-sm font-semibold ${SIGNAL_STYLE[s.signal]}`}>
                  {s.signal}
                </span>
                <span className="text-xs text-neutral-500">as of {date(s.candle_close)}</span>
              </div>
              <div className="mt-3">
                <div className="flex justify-between text-xs text-neutral-500 mb-1">
                  <span>Confidence</span><span>{s.confidence}</span>
                </div>
                <div className="h-1.5 rounded-full bg-neutral-800 overflow-hidden">
                  <div
                    className={
                      s.signal === "SELL" ? "h-full bg-red-400" :
                      s.signal === "BUY" ? "h-full bg-emerald-400" : "h-full bg-neutral-600"
                    }
                    style={{ width: `${s.confidence}%` }}
                  />
                </div>
              </div>
            </div>
          ))}
        </section>

        {/* Recent history */}
        <section>
          <h2 className="text-sm font-medium text-neutral-300 mb-3">Recent signals</h2>
          <div className="overflow-x-auto rounded-xl border border-neutral-800">
            <table className="w-full text-sm">
              <thead className="text-neutral-400 border-b border-neutral-800 text-left">
                <tr><th className="px-4 py-2 font-medium">Date</th>
                  <th className="px-4 py-2 font-medium">Rule</th>
                  <th className="px-4 py-2 font-medium">Signal</th>
                  <th className="px-4 py-2 font-medium">Confidence</th></tr>
              </thead>
              <tbody>
                {history.map((s, i) => (
                  <tr key={i} className="border-b border-neutral-900">
                    <td className="px-4 py-2 text-neutral-400">{date(s.candle_close)}</td>
                    <td className="px-4 py-2 text-neutral-400">{RULE_LABELS[s.rule] ?? s.rule}</td>
                    <td className="px-4 py-2">
                      <span className={
                        s.signal === "BUY" ? "text-emerald-400" :
                        s.signal === "SELL" ? "text-red-400" : "text-neutral-400"
                      }>{s.signal}</span>
                    </td>
                    <td className="px-4 py-2 text-neutral-400">{s.confidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-neutral-600">
            Signals are rule-based readings on closed daily candles. Confidence is
            a deterministic conviction score, not a probability of profit.
          </p>
        </section>
      </main>
    </>
  );
}
