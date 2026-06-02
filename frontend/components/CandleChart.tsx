"use client";

import { CandleOut } from "@/lib/types";

/** Lightweight SVG candlestick chart (no chart dependency). */
export function CandleChart({ candles }: { candles: CandleOut[] }) {
  if (!candles || candles.length < 2) {
    return <div className="text-sm text-neutral-500">Loading chart…</div>;
  }

  const W = 820;
  const H = 320;
  const P = 10;
  const max = Math.max(...candles.map((c) => c.high));
  const min = Math.min(...candles.map((c) => c.low));
  const span = max - min || 1;
  const n = candles.length;
  const slot = (W - 2 * P) / n;
  const bw = Math.max(1.2, slot * 0.62);

  const y = (v: number) => P + (1 - (v - min) / span) * (H - 2 * P);
  const cx = (i: number) => P + slot * i + slot / 2;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-80" preserveAspectRatio="none">
      {candles.map((c, i) => {
        const up = c.close >= c.open;
        const color = up ? "#34d399" : "#f87171";
        const yo = y(c.open);
        const yc = y(c.close);
        const top = Math.min(yo, yc);
        const bodyH = Math.max(0.8, Math.abs(yc - yo));
        return (
          <g key={i}>
            <line
              x1={cx(i)}
              x2={cx(i)}
              y1={y(c.high)}
              y2={y(c.low)}
              stroke={color}
              strokeWidth="1"
              vectorEffect="non-scaling-stroke"
            />
            <rect x={cx(i) - bw / 2} y={top} width={bw} height={bodyH} fill={color}>
              <title>{`O ${c.open}  H ${c.high}  L ${c.low}  C ${c.close}`}</title>
            </rect>
          </g>
        );
      })}
    </svg>
  );
}
