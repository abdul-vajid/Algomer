"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { RULE_LABELS, ScannerRow } from "@/lib/types";

const RULES = ["ema_crossover", "macd_crossover", "rsi", "donchian", "volume_breakout"];
const REFRESH_MS = 15_000;

const cellCls = (sig?: string) =>
  sig === "BUY"
    ? "text-emerald-400"
    : sig === "SELL"
      ? "text-red-400"
      : "text-neutral-500";

export default function ScannerPage() {
  const user = useUser();
  const router = useRouter();
  const [rows, setRows] = useState<ScannerRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    if (!user) return;
    const load = () =>
      apiFetch<ScannerRow[]>("/api/v1/scanner")
        .then((r) => {
          setRows(r);
          setError(null);
        })
        .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [user]);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const fmt = (v: number | null) =>
    v === null ? "—" : v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: v >= 1 ? 2 : 5 });

  return (
    <>
      <Nav />
      <main className="w-full px-3 sm:px-5 py-4 flex flex-col h-[calc(100vh-7.5rem)] min-h-[520px]">
        <div className="flex items-center justify-between mb-3 shrink-0">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Scanner
            <InfoButton
              title="Live scanner"
              text="Every coin's current signal stance per rule, side by side — spot setups across the whole watchlist at a glance instead of flipping charts. Green = BUY, red = SELL, grey = HOLD. Daily-timeframe signals; prices are live. Click a coin to set an alert."
            />
          </h1>
          <span className="text-xs text-neutral-500">daily signals · live prices</span>
        </div>

        {error && <p className="text-sm text-red-400 mb-2">{error}</p>}

        <div className="flex-1 min-h-0 overflow-y-auto no-scrollbar rounded-xl border border-neutral-800">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-neutral-950/95 text-neutral-400 text-left">
              <tr className="border-b border-neutral-800">
                <th className="px-4 py-2.5 font-medium">Coin</th>
                <th className="px-4 py-2.5 font-medium">Price</th>
                <th className="px-4 py-2.5 font-medium">24h</th>
                {RULES.map((r) => (
                  <th key={r} className="px-4 py-2.5 font-medium">{RULE_LABELS[r]}</th>
                ))}
                <th className="px-4 py-2.5"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const up = (row.change_pct_24h ?? 0) >= 0;
                return (
                  <tr key={row.symbol} className="border-b border-neutral-900 hover:bg-neutral-900/40">
                    <td className="px-4 py-3 font-medium">{row.symbol.replace("/USDT", "")}</td>
                    <td className="px-4 py-3 tabular-nums">{fmt(row.price)}</td>
                    <td className={`px-4 py-3 tabular-nums ${up ? "text-emerald-400" : "text-red-400"}`}>
                      {row.change_pct_24h === null ? "—" : `${up ? "▲" : "▼"} ${Math.abs(row.change_pct_24h).toFixed(2)}%`}
                    </td>
                    {RULES.map((r) => {
                      const s = row.signals[r];
                      return (
                        <td key={r} className={`px-4 py-3 font-medium ${cellCls(s?.signal)}`}>
                          {s ? `${s.signal}` : "—"}
                          {s && s.signal !== "HOLD" && (
                            <span className="text-neutral-600 text-xs"> {s.confidence}</span>
                          )}
                        </td>
                      );
                    })}
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => router.push(`/alerts?symbol=${encodeURIComponent(row.symbol)}`)}
                        className="text-xs rounded-md border border-neutral-700 px-2 py-1 text-neutral-400 hover:bg-neutral-800 hover:text-neutral-100 transition"
                      >
                        + Alert
                      </button>
                    </td>
                  </tr>
                );
              })}
              {rows.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-6 text-center text-neutral-500">Loading…</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </main>
    </>
  );
}
