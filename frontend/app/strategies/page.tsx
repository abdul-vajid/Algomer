"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { pct, signClass } from "@/lib/format";
import { RULE_LABELS, STRATEGY_RULES, Strategy, SymbolOut } from "@/lib/types";

const TIMEFRAMES = ["15m", "1h", "4h", "1d"];

function summary(c: Record<string, unknown>): string {
  const rule = RULE_LABELS[c.rule as string] ?? (c.rule as string);
  const p = (c.params ?? {}) as Record<string, number>;
  const pstr = Object.keys(p).length ? ` (${Object.entries(p).map(([k, v]) => `${k} ${v}`).join(", ")})` : "";
  return `${c.symbol} · ${rule}${pstr} · ${c.timeframe}`;
}

export default function StrategiesPage() {
  const user = useUser();
  const router = useRouter();

  const [symbols, setSymbols] = useState<SymbolOut[]>([]);
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [name, setName] = useState("");
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [rule, setRule] = useState("ema_crossover");
  const [timeframe, setTimeframe] = useState("1d");
  const [fast, setFast] = useState(9);
  const [slow, setSlow] = useState(21);
  const [dEntry, setDEntry] = useState(20);
  const [dExit, setDExit] = useState(10);
  const [sl, setSl] = useState(0);
  const [tp, setTp] = useState(0);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  const load = useCallback(async () => {
    const s = await apiFetch<Strategy[]>("/api/v1/strategies");
    setStrategies(s);
  }, []);

  useEffect(() => {
    if (!user) return;
    apiFetch<SymbolOut[]>("/api/v1/market/symbols").then(setSymbols).catch(() => {});
    load().catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, [user, load]);

  function params(): Record<string, number> {
    if (rule === "ema_crossover" || rule === "macd_crossover") return { fast, slow };
    if (rule === "donchian") return { entry: dEntry, exit: dExit };
    if (rule === "rsi_reversion") return { period: 14 };
    return {};
  }

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch<Strategy>("/api/v1/strategies", {
        method: "POST",
        body: JSON.stringify({
          name: name || `${symbol} ${RULE_LABELS[rule]}`,
          symbol, timeframe, rule, params: params(), sl_pct: sl, tp_pct: tp,
        }),
      });
      setName("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create strategy");
    } finally {
      setBusy(false);
    }
  }

  async function startPaper(s: Strategy) {
    await apiFetch(`/api/v1/strategies/${s.id}/paper/start`, { method: "POST", body: JSON.stringify({ initial_capital: 10000 }) });
    load();
  }
  async function stopPaper(s: Strategy) {
    await apiFetch(`/api/v1/strategies/${s.id}/paper/stop`, { method: "POST" });
    load();
  }

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const inputCls = "rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none";

  return (
    <>
      <Nav />
      <main className="w-full max-w-[1400px] mx-auto px-4 py-6 space-y-6">
        <h1 className="text-lg font-semibold flex items-center gap-2">
          Strategies
          <InfoButton
            title="Strategies & paper trading"
            text="Save a strategy (coin + rule + risk settings), then run it in PAPER mode: a background engine trades it forward on live data with virtual money, so you can prove it works before risking real capital. Backtest = the past; paper = live, going forward. No real money."
          />
        </h1>

        {/* Create */}
        <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
          <h2 className="text-sm font-medium text-neutral-300 mb-4">New strategy</h2>
          <form onSubmit={create} className="flex flex-wrap items-end gap-3">
            <Field label="Name">
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="auto" className={`${inputCls} w-40`} />
            </Field>
            <Field label="Coin">
              <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className={inputCls}>
                {symbols.map((s) => <option key={s.canonical} value={s.canonical}>{s.canonical}</option>)}
              </select>
            </Field>
            <Field label="Rule">
              <select value={rule} onChange={(e) => setRule(e.target.value)} className={inputCls}>
                {STRATEGY_RULES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
            </Field>
            {(rule === "ema_crossover" || rule === "macd_crossover") && (
              <>
                <Field label="Fast"><input type="number" value={fast} onChange={(e) => setFast(+e.target.value)} className={`${inputCls} w-20`} /></Field>
                <Field label="Slow"><input type="number" value={slow} onChange={(e) => setSlow(+e.target.value)} className={`${inputCls} w-20`} /></Field>
              </>
            )}
            {rule === "donchian" && (
              <>
                <Field label="Entry period"><input type="number" value={dEntry} onChange={(e) => setDEntry(+e.target.value)} className={`${inputCls} w-24`} /></Field>
                <Field label="Exit period"><input type="number" value={dExit} onChange={(e) => setDExit(+e.target.value)} className={`${inputCls} w-24`} /></Field>
              </>
            )}
            <Field label="Timeframe">
              <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)} className={inputCls}>
                {TIMEFRAMES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </Field>
            <Field label="Stop %"><input type="number" value={sl} onChange={(e) => setSl(+e.target.value)} className={`${inputCls} w-20`} /></Field>
            <Field label="Take %"><input type="number" value={tp} onChange={(e) => setTp(+e.target.value)} className={`${inputCls} w-20`} /></Field>
            <button type="submit" disabled={busy}
              className="rounded-md bg-emerald-500 text-neutral-950 font-medium px-4 py-2 text-sm hover:bg-emerald-400 transition disabled:opacity-50">
              {busy ? "…" : "Create"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
        </section>

        {/* List */}
        <section>
          <h2 className="text-sm font-medium text-neutral-300 mb-3">Your strategies ({strategies.length})</h2>
          {strategies.length === 0 ? (
            <p className="text-sm text-neutral-500">No strategies yet — create one above.</p>
          ) : (
            <div className="space-y-2">
              {strategies.map((s) => (
                <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
                  <div className="cursor-pointer" onClick={() => router.push(`/strategies/${s.id}`)}>
                    <div className="text-sm font-medium flex items-center gap-2">
                      {s.name}
                      {s.paper?.active && <span className="text-[10px] uppercase tracking-wide text-emerald-400 border border-emerald-500/40 rounded px-1.5 py-0.5">paper live</span>}
                    </div>
                    <div className="text-xs text-neutral-500">{summary(s.config)}</div>
                  </div>
                  <div className="flex items-center gap-4">
                    {s.paper && (
                      <div className="text-right">
                        <div className={`text-sm font-semibold tabular-nums ${signClass(s.paper.return_pct)}`}>{pct(s.paper.return_pct)}</div>
                        <div className="text-xs text-neutral-500 tabular-nums">${s.paper.equity.toLocaleString("en-US", { maximumFractionDigits: 0 })}</div>
                      </div>
                    )}
                    {s.paper?.active ? (
                      <button onClick={() => stopPaper(s)} className="text-xs rounded-md border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800">Stop</button>
                    ) : (
                      <button onClick={() => startPaper(s)} className="text-xs rounded-md bg-emerald-500 text-neutral-950 font-medium px-3 py-1.5 hover:bg-emerald-400">Paper trade</button>
                    )}
                    <button onClick={() => router.push(`/strategies/${s.id}`)} className="text-xs text-neutral-400 hover:text-neutral-100">Open →</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-neutral-500">{label}</span>
      {children}
    </label>
  );
}
