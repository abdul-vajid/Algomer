"use client";

import { EquityPoint } from "@/lib/types";

export function EquityChart({
  points,
  startCapital,
  benchmark,
}: {
  points: EquityPoint[];
  startCapital?: number;
  benchmark?: EquityPoint[];
}) {
  if (!points || points.length < 2) {
    return <div className="text-sm text-neutral-500">No equity data.</div>;
  }

  const W = 820;
  const H = 280;
  const P = 10;
  const eq = points.map((p) => p.equity);
  const bench = benchmark && benchmark.length >= 2 ? benchmark.map((p) => p.equity) : [];
  const min = Math.min(...eq, ...bench, startCapital ?? Infinity);
  const max = Math.max(...eq, ...bench, startCapital ?? -Infinity);
  const span = max - min || 1;
  const n = points.length;

  const x = (i: number, len: number) => P + (i / (len - 1)) * (W - 2 * P);
  const y = (v: number) => P + (1 - (v - min) / span) * (H - 2 * P);

  const line = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${x(i, n).toFixed(1)},${y(p.equity).toFixed(1)}`)
    .join(" ");
  const area = `${line} L${x(n - 1, n).toFixed(1)},${(H - P).toFixed(1)} L${x(0, n).toFixed(1)},${(H - P).toFixed(1)} Z`;
  const benchLine = bench.length
    ? bench.map((v, i) => `${i === 0 ? "M" : "L"}${x(i, bench.length).toFixed(1)},${y(v).toFixed(1)}`).join(" ")
    : "";

  const up = eq[eq.length - 1] >= eq[0];
  const stroke = up ? "#34d399" : "#f87171";

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-72" preserveAspectRatio="none">
      <defs>
        <linearGradient id="eqfill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.25" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      {startCapital !== undefined && (
        <line x1={P} x2={W - P} y1={y(startCapital)} y2={y(startCapital)} stroke="#525252" strokeDasharray="4 4" strokeWidth="1" />
      )}
      <path d={area} fill="url(#eqfill)" />
      {benchLine && (
        <path d={benchLine} fill="none" stroke="#737373" strokeWidth="1.5" strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />
      )}
      <path d={line} fill="none" stroke={stroke} strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
