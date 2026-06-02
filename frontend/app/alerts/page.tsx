"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { date } from "@/lib/format";
import { Alert, AlertEvent, AlertKind, RULE_LABELS, SymbolOut } from "@/lib/types";

const SIGNAL_RULES = ["ema_crossover", "macd_crossover", "rsi", "volume_breakout"];
const TIMEFRAMES = ["5m", "15m", "1h", "4h", "1d"];

function describe(a: Alert): string {
  const c = a.config as Record<string, string | number>;
  if (a.kind === "signal") return `${RULE_LABELS[c.rule as string] ?? c.rule} → ${c.side} · ${a.timeframe}`;
  if (a.kind === "rsi") return `RSI ${c.period ?? 14} ${c.op} ${c.value} · ${a.timeframe}`;
  return `Price ${c.op} $${c.value}`;
}

export default function AlertsPage() {
  const user = useUser();
  const router = useRouter();

  const [symbols, setSymbols] = useState<SymbolOut[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // form
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [kind, setKind] = useState<AlertKind>("signal");
  const [timeframe, setTimeframe] = useState("1h");
  const [rule, setRule] = useState("ema_crossover");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [op, setOp] = useState<"above" | "below">("above");
  const [value, setValue] = useState<number>(0);
  const [period, setPeriod] = useState(14);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  // prefill symbol from ?symbol=
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("symbol");
    if (q) setSymbol(q);
  }, []);

  const loadAll = useCallback(async () => {
    const [a, e] = await Promise.all([
      apiFetch<Alert[]>("/api/v1/alerts"),
      apiFetch<AlertEvent[]>("/api/v1/notifications?limit=50"),
    ]);
    setAlerts(a);
    setEvents(e);
  }, []);

  useEffect(() => {
    if (!user) return;
    apiFetch<SymbolOut[]>("/api/v1/market/symbols").then(setSymbols).catch(() => {});
    loadAll().catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
    // mark notifications read when viewing this page
    apiFetch("/api/v1/notifications/read", { method: "POST" }).catch(() => {});
  }, [user, loadAll]);

  function buildConfig(): Record<string, unknown> {
    if (kind === "signal") return { rule, side };
    if (kind === "rsi") return { period, op, value };
    return { op, value };
  }

  async function createAlert(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch<Alert>("/api/v1/alerts", {
        method: "POST",
        body: JSON.stringify({ symbol, timeframe, kind, config: buildConfig() }),
      });
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create alert");
    } finally {
      setBusy(false);
    }
  }

  async function toggle(a: Alert) {
    await apiFetch(`/api/v1/alerts/${a.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !a.enabled }) });
    loadAll();
  }
  async function remove(a: Alert) {
    await apiFetch(`/api/v1/alerts/${a.id}`, { method: "DELETE" });
    loadAll();
  }

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const inputCls =
    "rounded-md bg-neutral-900 border border-neutral-700 px-3 py-2 text-sm focus:border-emerald-500 outline-none";

  return (
    <>
      <Nav />
      <main className="w-full max-w-[1400px] mx-auto px-4 py-6 space-y-6">
        <h1 className="text-lg font-semibold flex items-center gap-2">
          Alerts
          <InfoButton
            title="Alerts"
            text="A server-side watcher checks your conditions across the market and notifies you (the 🔔 in the nav) when one triggers — so you don't have to stare at charts. Signal: a rule flips to BUY/SELL. RSI: crosses a level. Price: crosses a level. Alerts fire once per event, not repeatedly."
          />
        </h1>

        {/* Create */}
        <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-5">
          <h2 className="text-sm font-medium text-neutral-300 mb-4">New alert</h2>
          <form onSubmit={createAlert} className="flex flex-wrap items-end gap-3">
            <Field label="Coin">
              <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className={inputCls}>
                {symbols.map((s) => <option key={s.canonical} value={s.canonical}>{s.canonical}</option>)}
              </select>
            </Field>
            <Field label="Type">
              <select value={kind} onChange={(e) => setKind(e.target.value as AlertKind)} className={inputCls}>
                <option value="signal">Signal flip</option>
                <option value="rsi">RSI crosses</option>
                <option value="price">Price crosses</option>
              </select>
            </Field>

            {kind === "signal" && (
              <>
                <Field label="Rule">
                  <select value={rule} onChange={(e) => setRule(e.target.value)} className={inputCls}>
                    {SIGNAL_RULES.map((r) => <option key={r} value={r}>{RULE_LABELS[r]}</option>)}
                  </select>
                </Field>
                <Field label="Side">
                  <select value={side} onChange={(e) => setSide(e.target.value as "BUY" | "SELL")} className={inputCls}>
                    <option value="BUY">BUY</option>
                    <option value="SELL">SELL</option>
                  </select>
                </Field>
              </>
            )}
            {kind === "rsi" && (
              <>
                <Field label="Period">
                  <input type="number" min={2} value={period} onChange={(e) => setPeriod(+e.target.value)} className={`${inputCls} w-20`} />
                </Field>
                <Field label="Op">
                  <select value={op} onChange={(e) => setOp(e.target.value as "above" | "below")} className={inputCls}>
                    <option value="below">below</option>
                    <option value="above">above</option>
                  </select>
                </Field>
                <Field label="Level">
                  <input type="number" value={value} onChange={(e) => setValue(+e.target.value)} className={`${inputCls} w-24`} />
                </Field>
              </>
            )}
            {kind === "price" && (
              <>
                <Field label="Op">
                  <select value={op} onChange={(e) => setOp(e.target.value as "above" | "below")} className={inputCls}>
                    <option value="above">above</option>
                    <option value="below">below</option>
                  </select>
                </Field>
                <Field label="Price (USDT)">
                  <input type="number" value={value} onChange={(e) => setValue(+e.target.value)} className={`${inputCls} w-32`} />
                </Field>
              </>
            )}

            {kind !== "price" && (
              <Field label="Timeframe">
                <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)} className={inputCls}>
                  {TIMEFRAMES.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
            )}

            <button type="submit" disabled={busy}
              className="rounded-md bg-emerald-500 text-neutral-950 font-medium px-4 py-2 text-sm hover:bg-emerald-400 transition disabled:opacity-50">
              {busy ? "…" : "Create alert"}
            </button>
          </form>
          {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
          <p className="mt-3 text-xs text-neutral-600">
            Conditions are checked by a background scanner. Alerts notify in-app (🔔); they never place trades.
          </p>
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* My alerts */}
          <section>
            <h2 className="text-sm font-medium text-neutral-300 mb-3">Your alerts ({alerts.length})</h2>
            <div className="space-y-2">
              {alerts.length === 0 && <p className="text-sm text-neutral-500">No alerts yet.</p>}
              {alerts.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
                  <div>
                    <div className="text-sm font-medium">{a.symbol}</div>
                    <div className="text-xs text-neutral-500">{describe(a)}</div>
                    {a.last_fired_at && <div className="text-xs text-emerald-500/80">last fired {date(a.last_fired_at)}</div>}
                  </div>
                  <div className="flex items-center gap-2">
                    <button onClick={() => toggle(a)}
                      className={`text-xs rounded-md px-2 py-1 border transition ${a.enabled ? "border-emerald-500/40 text-emerald-400" : "border-neutral-700 text-neutral-500"}`}>
                      {a.enabled ? "On" : "Off"}
                    </button>
                    <button onClick={() => remove(a)} className="text-xs text-neutral-500 hover:text-red-400 transition">Delete</button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Notifications */}
          <section>
            <h2 className="text-sm font-medium text-neutral-300 mb-3">Recent triggers</h2>
            <div className="space-y-2">
              {events.length === 0 && <p className="text-sm text-neutral-500">No triggers yet.</p>}
              {events.map((e) => (
                <div key={e.id} className="rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
                  <div className="text-sm">{e.message}</div>
                  <div className="text-xs text-neutral-600">{new Date(e.triggered_at).toLocaleString()}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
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
