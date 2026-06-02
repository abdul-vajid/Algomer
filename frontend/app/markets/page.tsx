"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { TradingChart } from "@/components/TradingChart";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { CandleOut, PriceOut } from "@/lib/types";

const PRICES_MS = 12_000; // watchlist + header price refresh
const CANDLE_MS = 20_000; // chart candle refresh
const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"];
const TF_LIMIT: Record<string, number> = {
  "1m": 180, "5m": 180, "15m": 180, "1h": 160, "4h": 140, "1d": 180,
};
const HISTORY_BATCH = 300; // candles loaded per lazy "load older" step

// merge candle batches by open_time (later batch wins for duplicates), ascending
function mergeCandles(a: CandleOut[], b: CandleOut[]): CandleOut[] {
  const map = new Map<string, CandleOut>();
  for (const c of a) map.set(c.open_time, c);
  for (const c of b) map.set(c.open_time, c);
  return Array.from(map.values()).sort((x, y) =>
    x.open_time < y.open_time ? -1 : x.open_time > y.open_time ? 1 : 0,
  );
}

export default function MarketsPage() {
  const user = useUser();
  const router = useRouter();

  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1h");
  const [chartType, setChartType] = useState<"candles" | "area">("candles");
  const [prices, setPrices] = useState<PriceOut[]>([]);
  const [candles, setCandles] = useState<CandleOut[]>([]);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadingMore = useRef(false);
  const noMore = useRef(false);
  const oldest = useRef<string | null>(null);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    oldest.current = candles[0]?.open_time ?? null;
  }, [candles]);

  const loadPrices = useCallback(async () => {
    try {
      const p = await apiFetch<PriceOut[]>("/api/v1/market/prices");
      setPrices(p);
      setUpdatedAt(new Date());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Price feed error");
    }
  }, []);

  const loadCandles = useCallback(async () => {
    try {
      const c = await apiFetch<CandleOut[]>(
        `/api/v1/market/ohlcv?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}&limit=${TF_LIMIT[timeframe] ?? 160}`,
      );
      setCandles((prev) => mergeCandles(prev, c)); // keep any older history loaded
    } catch {
      /* keep previous */
    }
  }, [symbol, timeframe]);

  // lazy-load older candles when the chart is panned near its left edge
  const loadMore = useCallback(async () => {
    if (loadingMore.current || noMore.current || !oldest.current) return;
    loadingMore.current = true;
    try {
      const older = await apiFetch<CandleOut[]>(
        `/api/v1/market/ohlcv?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}` +
          `&limit=${HISTORY_BATCH}&before=${encodeURIComponent(oldest.current)}`,
      );
      if (!older.length) noMore.current = true;
      else setCandles((prev) => mergeCandles(older, prev));
    } catch {
      /* ignore */
    } finally {
      loadingMore.current = false;
    }
  }, [symbol, timeframe]);

  useEffect(() => {
    if (!user) return;
    loadPrices();
    const id = setInterval(loadPrices, PRICES_MS);
    return () => clearInterval(id);
  }, [user, loadPrices]);

  // clear candles + history state on symbol/timeframe change so the chart never
  // sees stale data from the previous selection (avoids out-of-order updates)
  useEffect(() => {
    setCandles([]);
    noMore.current = false;
    loadingMore.current = false;
    oldest.current = null;
  }, [symbol, timeframe]);

  useEffect(() => {
    if (!user) return;
    loadCandles();
    const id = setInterval(loadCandles, CANDLE_MS);
    return () => clearInterval(id);
  }, [user, loadCandles]);

  const [, force] = useState(0);
  useEffect(() => {
    const id = setInterval(() => force((x) => x + 1), 1000);
    return () => clearInterval(id);
  }, []);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const current = prices.find((p) => p.symbol === symbol);

  // live-update the last candle's close with the current price
  const liveCandles = candles.map((c) => ({ ...c }));
  if (current && liveCandles.length) {
    const last = liveCandles[liveCandles.length - 1];
    last.close = current.price;
    last.high = Math.max(last.high, current.price);
    last.low = Math.min(last.low, current.price);
  }

  const up = (current?.change_pct_24h ?? 0) >= 0;
  const ago = updatedAt ? Math.max(0, Math.round((Date.now() - updatedAt.getTime()) / 1000)) : null;
  const fmtPrice = (v: number) =>
    v.toLocaleString("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: v >= 1 ? 2 : 5,
    });

  return (
    <>
      <Nav />
      <main className="w-full px-3 sm:px-5 py-4 flex flex-col h-[calc(100vh-7.5rem)] min-h-[520px]">
        {/* page header */}
        <div className="flex items-center justify-between mb-3 shrink-0">
          <h1 className="text-lg font-semibold flex items-center gap-2">
            Markets
            <InfoButton
              title="Markets"
              text="Pick a coin on the left, a timeframe up top, and candles or area. The chart is interactive — drag to pan, scroll/pinch to zoom, hover for the crosshair. Live prices come from Binance (polled); the latest candle updates in place as the price moves."
            />
          </h1>
          <div className="text-xs text-neutral-500 flex items-center gap-2">
            <span className="inline-block w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            {ago === null ? "connecting…" : `live · updated ${ago}s ago`}
          </div>
        </div>

        {error && <p className="text-sm text-red-400 mb-2 shrink-0">{error}</p>}

        {/* content fills remaining height */}
        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[240px_minmax(0,1fr)] gap-4">
          {/* Left: scrollable watchlist with fixed height */}
          <aside className="flex flex-col min-h-0 rounded-xl border border-neutral-800 bg-neutral-900/40 overflow-hidden">
            <div className="px-3 py-2 text-xs uppercase tracking-wide text-neutral-500 border-b border-neutral-800 shrink-0">
              Watchlist
            </div>
            <ul className="flex-1 min-h-0 overflow-y-auto no-scrollbar">
              {prices.map((p) => {
                const sel = p.symbol === symbol;
                const pUp = p.change_pct_24h >= 0;
                return (
                  <li key={p.symbol}>
                    <button
                      onClick={() => setSymbol(p.symbol)}
                      className={`w-full flex items-center justify-between px-3 py-2.5 text-left transition border-l-2 ${
                        sel ? "bg-neutral-800/60 border-emerald-400" : "border-transparent hover:bg-neutral-800/30"
                      }`}
                    >
                      <div>
                        <div className="text-sm font-medium">{p.symbol.replace("/USDT", "")}</div>
                        <div className="text-xs text-neutral-500 tabular-nums">{fmtPrice(p.price)}</div>
                      </div>
                      <div className={`text-xs font-medium tabular-nums ${pUp ? "text-emerald-400" : "text-red-400"}`}>
                        {pUp ? "▲" : "▼"} {Math.abs(p.change_pct_24h).toFixed(2)}%
                      </div>
                    </button>
                  </li>
                );
              })}
              {prices.length === 0 && <li className="px-3 py-4 text-sm text-neutral-500">Loading coins…</li>}
            </ul>
          </aside>

          {/* Right: chart panel fills height */}
          <section className="flex flex-col min-h-0 rounded-xl border border-neutral-800 bg-neutral-900/40 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3 shrink-0">
              <div className="flex items-end gap-3">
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
              <div className="flex items-center gap-2">
                <div className="flex rounded-md border border-neutral-700 overflow-hidden">
                  {TIMEFRAMES.map((tf) => (
                    <button
                      key={tf}
                      onClick={() => setTimeframe(tf)}
                      className={`px-2.5 py-1.5 text-xs transition ${
                        timeframe === tf ? "bg-emerald-500 text-neutral-950" : "text-neutral-400 hover:bg-neutral-800"
                      }`}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
                <div className="flex rounded-md border border-neutral-700 overflow-hidden">
                  {(["candles", "area"] as const).map((ct) => (
                    <button
                      key={ct}
                      onClick={() => setChartType(ct)}
                      className={`px-2.5 py-1.5 text-xs capitalize transition ${
                        chartType === ct ? "bg-emerald-500 text-neutral-950" : "text-neutral-400 hover:bg-neutral-800"
                      }`}
                    >
                      {ct}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* chart grows to fill (persistent — updates in place) */}
            <div className="flex-1 min-h-0">
              <TradingChart
                candles={liveCandles}
                type={chartType}
                resetKey={`${symbol}-${timeframe}`}
                onReachStart={loadMore}
              />
            </div>

            {current && (
              <div className="text-xs text-neutral-600 mt-2 shrink-0">
                24h high {fmtPrice(current.high_24h)} · low {fmtPrice(current.low_24h)} · drag to pan, scroll to zoom
              </div>
            )}
          </section>
        </div>
      </main>
    </>
  );
}
