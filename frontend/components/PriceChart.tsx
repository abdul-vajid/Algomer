"use client";

interface Pt {
  t: string;
  value: number;
}

/** Lightweight live price area chart (SVG, no chart dependency). */
export function PriceChart({ points }: { points: Pt[] }) {
  if (!points || points.length < 2) {
    return <div className="text-sm text-neutral-500">Loading chart…</div>;
  }

  const W = 820;
  const H = 300;
  const P = 10;
  const vals = points.map((p) => p.value);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || 1;
  const n = points.length;

  const x = (i: number) => P + (i / (n - 1)) * (W - 2 * P);
  const y = (v: number) => P + (1 - (v - min) / span) * (H - 2 * P);

  const line = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`)
    .join(" ");
  const area = `${line} L${x(n - 1).toFixed(1)},${(H - P).toFixed(1)} L${x(0).toFixed(1)},${(H - P).toFixed(1)} Z`;

  const up = vals[vals.length - 1] >= vals[0];
  const stroke = up ? "#34d399" : "#f87171";
  const lastX = x(n - 1);
  const lastY = y(vals[vals.length - 1]);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-80" preserveAspectRatio="none">
      <defs>
        <linearGradient id="pxfill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.22" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#pxfill)" />
      <path d={line} fill="none" stroke={stroke} strokeWidth="2" vectorEffect="non-scaling-stroke" />
      {/* live point */}
      <circle cx={lastX} cy={lastY} r="3.5" fill={stroke} />
      <circle cx={lastX} cy={lastY} r="6" fill={stroke} opacity="0.3">
        <animate attributeName="r" values="4;9;4" dur="1.6s" repeatCount="indefinite" />
        <animate attributeName="opacity" values="0.4;0;0.4" dur="1.6s" repeatCount="indefinite" />
      </circle>
    </svg>
  );
}
