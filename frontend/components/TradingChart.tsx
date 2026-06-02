"use client";

import { useEffect, useRef } from "react";
import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type SeriesType,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { CandleOut } from "@/lib/types";

type ChartType = "candles" | "area";

function toBar(c: CandleOut, type: ChartType) {
  const time = Math.floor(new Date(c.open_time).getTime() / 1000) as UTCTimestamp;
  return type === "candles"
    ? { time, open: c.open, high: c.high, low: c.low, close: c.close }
    : { time, value: c.close };
}

function toData(candles: CandleOut[], type: ChartType) {
  // ensure strictly-increasing unique times (lightweight-charts requirement)
  const seen = new Set<number>();
  const out: ReturnType<typeof toBar>[] = [];
  for (const c of candles) {
    const bar = toBar(c, type);
    if (!seen.has(bar.time as number)) {
      seen.add(bar.time as number);
      out.push(bar);
    }
  }
  return out;
}

/**
 * Interactive price chart (TradingView lightweight-charts): drag to pan,
 * scroll/pinch to zoom, crosshair on hover. `resetKey` (symbol+timeframe)
 * tells it when the dataset truly changed (fit to view) vs. a live tick
 * (update the last bar without disturbing the user's pan/zoom).
 */
export function TradingChart({
  candles,
  type,
  resetKey,
}: {
  candles: CandleOut[];
  type: ChartType;
  resetKey: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<SeriesType> | null>(null);
  const lastReset = useRef<string>("");
  const lastBarTime = useRef<number>(-1);

  // create chart + series (recreate on chart-type change)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#a3a3a3",
        fontFamily: "var(--font-geist-sans), sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(64,64,64,0.3)" },
        horzLines: { color: "rgba(64,64,64,0.3)" },
      },
      timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#333" },
      rightPriceScale: { borderColor: "#333" },
      crosshair: { mode: 1 },
    });
    chartRef.current = chart;

    seriesRef.current =
      type === "candles"
        ? chart.addSeries(CandlestickSeries, {
            upColor: "#34d399",
            downColor: "#f87171",
            wickUpColor: "#34d399",
            wickDownColor: "#f87171",
            borderVisible: false,
          })
        : chart.addSeries(AreaSeries, {
            lineColor: "#34d399",
            topColor: "rgba(52,211,153,0.3)",
            bottomColor: "rgba(52,211,153,0)",
            lineWidth: 2,
          });

    // force the data effect to do a full setData (don't seed from stale props)
    lastReset.current = "";
    lastBarTime.current = -1;

    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [type]);

  // data updates: full setData on a new dataset (symbol/timeframe), else
  // live-update the last bar. Guarded so update() never gets an out-of-order
  // time (which lightweight-charts rejects).
  useEffect(() => {
    const s = seriesRef.current;
    if (!s || !candles.length) return;

    const data = toData(candles, type);
    const newLast = data[data.length - 1].time as number;
    const isNewDataset = resetKey !== lastReset.current;

    if (isNewDataset || newLast < lastBarTime.current) {
      // price precision based on magnitude (BTC ~2dp, POL ~5dp)
      const maxv = Math.max(...candles.map((c) => c.high || c.close), 0);
      const precision = maxv >= 100 ? 2 : maxv >= 1 ? 3 : maxv >= 0.01 ? 5 : 6;
      s.applyOptions({
        priceFormat: { type: "price", precision, minMove: 1 / 10 ** precision },
      });
      s.setData(data);
      chartRef.current?.timeScale().fitContent();
      lastReset.current = resetKey;
    } else {
      s.update(toBar(candles[candles.length - 1], type) as never);
    }
    lastBarTime.current = newLast;
  }, [candles, resetKey, type]);

  return <div ref={containerRef} className="h-full w-full" />;
}
