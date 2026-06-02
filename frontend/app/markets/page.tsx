"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { PriceChart } from "@/components/PriceChart";
import { CandleChart } from "@/components/CandleChart";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { CandleOut, PriceOut, SymbolOut } from "@/lib/types";

const PRICE_MS = 15_000; // live price refresh
const CANDLE_MS = 60_000; // candle refresh
const TIMEFRAMES = ["1h", "1d"];

export default function MarketsPage() {
  const user = useUser();
  const router = useRouter();

  const [symbols, setSymbols] = useState<SymbolOut[]>([]);
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("1h");
  const [chartType, setChartType] = useState<"candles" | "area">("candles");
  const [price, setPrice] = useState<PriceOut | null>(null);
  const [candles, setCandles] = useState<CandleOut[]>([]);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  useEffect(() => {
    if (!user) return;
    apiFetch<SymbolOut[]>("/api/v1/market/symbols").then(setSymbols).catch(() => {});
  }, [user]);

  const loadPrice = useCallback(async () => {
    try {
      const p = await apiFetch<PriceOut>(`/api/v1/market/price?symbol=${encodeURIComponent(symbol)}`);
      setPrice(p);
      setUpdatedAt(new Date());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Price feed error");
    }
  }, [symbol]);

  const loadCandles = useCallback(async () => {
    try {
      const c = await apiFetch<CandleOut[]>(
        `/api/v1/market/ohlcv?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}&limit=${timeframe === "1h" ? 168 : 90}`,
      );
      setCandles(c);
    } catch {
      /* keep previous */
    }
  }, [symbol, timeframe]);

  // poll price
  useEffect(() => {
    if (!user) return;
    loadPrice();
    const id = setInterval(loadPrice, PRICE_MS);
    return () => clearInterval(id);
  }, [user, loadPrice]);

  // poll candles
  useEffect(() => {
    if (!user) return;
    loadCandles();
    const id = setInterval(loadCandles, CANDLE_MS);
    return () => clearInterval(id);
  }, [user, loadCandles]);

  // tick "updated Ns ago"
  const [, force] = useState(0);
  const tick = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => {
    tick.current = setInterval(() => force((x) => x + 1), 1000);
    return () => {
      if (tick.current) clearInterval(tick.current);
    };
  }, []);

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  // area chart: stored closes + live price appended as the latest point
  const points = candles.map((c) => ({ t: c.open_time, value: c.close }));
  if (price && points.length) points.push({ t: new Date().toISOString(), value: price.price });

  // candle chart: update the latest candle's close (and H/L) with the live price
  const liveCandles = candles.map((c) => ({ ...c }));
  if (price && liveCandles.length) {
    const last = liveCandles[liveCandles.length - 1];
    last.close = price.price;
    last.high = Math.max(last.high, price.price);
    last.low = Math.min(last.low, price.price);
  }

  const up = (price?.change_pct_24h ?? 0) >= 0;
  const ago = updatedAt ? Math.max(0, Math.round((Date.now() - updatedAt.getTime()) / 1000)) : null;

  return (
    <>
      <Nav />
      <main className="mx-auto max-w-5xl px-4 py-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <select
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              className="rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none"
            >
              {symbols.map((s) => (
                <option key={s.canonical} value={s.canonical}>{s.canonical}</option>
              ))}
            </select>
            <div className="flex rounded-md border border-neutral-700 overflow-hidden">
              {TIMEFRAMES.map((tf) => (
                <button
                  key={tf}
                  onClick={() => setTimeframe(tf)}
                  className={`px-3 py-2 text-sm transition ${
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
                  className={`px-3 py-2 text-sm capitalize transition ${
                    chartType === ct ? "bg-emerald-500 text-neutral-950" : "text-neutral-400 hover:bg-neutral-800"
                  }`}
                >
                  {ct}
                </button>
              ))}
            </div>
            <InfoButton
              title="Markets"
              text="Live price is fetched from Binance every 15s; candles refresh every 60s (polling, not websockets). Green = price up over the window, red = down. Switch between candlesticks (open/high/low/close per period) and a smoothed area line."
            />
          </div>
          <div className="text-xs text-neutral-500 flex items-center gap-2">
            <span className="inline-block w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            {ago === null ? "connecting…" : `live · updated ${ago}s ago`}
          </div>
        </div>

        {error && <p className="text-sm text-red-400">{error}</p>}

        {/* Live price header */}
        <div className="flex items-end gap-4">
          <div>
            <div className="text-sm text-neutral-500">{symbol}</div>
            <div className="text-3xl font-semibold tabular-nums">
              {price ? price.price.toLocaleString("en-US", { style: "currency", currency: "USD" }) : "—"}
            </div>
          </div>
          {price && (
            <div className={`pb-1 text-sm font-medium ${up ? "text-emerald-400" : "text-red-400"}`}>
              {up ? "▲" : "▼"} {Math.abs(price.change_pct_24h).toFixed(2)}% <span className="text-neutral-500">24h</span>
            </div>
          )}
        </div>

        {/* Chart */}
        <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
          {chartType === "candles" ? (
            <CandleChart candles={liveCandles} />
          ) : (
            <PriceChart points={points} />
          )}
          <div className="flex justify-between text-xs text-neutral-600 mt-2">
            <span>{timeframe === "1h" ? "Last 7 days · 1h candles" : "Last 90 days · daily candles"}</span>
            {price && (
              <span>
                24h H {price.high_24h.toLocaleString()} · L {price.low_24h.toLocaleString()}
              </span>
            )}
          </div>
        </section>

        <p className="text-xs text-neutral-600">
          Price is fetched live from Binance every {PRICE_MS / 1000}s; candles refresh
          every {CANDLE_MS / 1000}s. Real market data, polled (no websockets).
        </p>
      </main>
    </>
  );
}
