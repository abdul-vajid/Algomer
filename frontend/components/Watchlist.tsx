"use client";

import { PriceOut } from "@/lib/types";

const fmtPrice = (v: number) =>
  v.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: v >= 1 ? 2 : 5,
  });

/** Shared left-rail coin list with live price + 24h change. Fixed-height,
 * internally scrollable (no visible scrollbar). */
export function Watchlist({
  prices,
  selected,
  onSelect,
}: {
  prices: PriceOut[];
  selected: string;
  onSelect: (symbol: string) => void;
}) {
  return (
    <aside className="flex flex-col min-h-0 rounded-xl border border-neutral-800 bg-neutral-900/40 overflow-hidden">
      <div className="px-3 py-2 text-xs uppercase tracking-wide text-neutral-500 border-b border-neutral-800 shrink-0">
        Watchlist
      </div>
      <ul className="flex-1 min-h-0 overflow-y-auto no-scrollbar">
        {prices.map((p) => {
          const sel = p.symbol === selected;
          const up = p.change_pct_24h >= 0;
          return (
            <li key={p.symbol}>
              <button
                onClick={() => onSelect(p.symbol)}
                className={`w-full flex items-center justify-between px-3 py-2.5 text-left transition border-l-2 ${
                  sel ? "bg-neutral-800/60 border-emerald-400" : "border-transparent hover:bg-neutral-800/30"
                }`}
              >
                <div>
                  <div className="text-sm font-medium">{p.symbol.replace("/USDT", "")}</div>
                  <div className="text-xs text-neutral-500 tabular-nums">{fmtPrice(p.price)}</div>
                </div>
                <div className={`text-xs font-medium tabular-nums ${up ? "text-emerald-400" : "text-red-400"}`}>
                  {up ? "▲" : "▼"} {Math.abs(p.change_pct_24h).toFixed(2)}%
                </div>
              </button>
            </li>
          );
        })}
        {prices.length === 0 && <li className="px-3 py-4 text-sm text-neutral-500">Loading coins…</li>}
      </ul>
    </aside>
  );
}
