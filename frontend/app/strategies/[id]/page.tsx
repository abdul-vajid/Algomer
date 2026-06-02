"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { Nav } from "@/components/Nav";
import { InfoButton } from "@/components/InfoButton";
import { apiFetch } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { pct, money, date, signClass } from "@/lib/format";
import { PaperStatus, RULE_LABELS, Strategy } from "@/lib/types";

export default function StrategyDetail() {
  const user = useUser();
  const router = useRouter();
  const id = useParams<{ id: string }>().id;

  const [strategy, setStrategy] = useState<Strategy | null>(null);
  const [paper, setPaper] = useState<PaperStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user === null) router.replace("/login");
  }, [user, router]);

  const load = useCallback(async () => {
    const s = await apiFetch<Strategy>(`/api/v1/strategies/${id}`);
    setStrategy(s);
    if (s.paper) {
      try {
        setPaper(await apiFetch<PaperStatus>(`/api/v1/strategies/${id}/paper`));
      } catch {
        setPaper(null);
      }
    } else {
      setPaper(null);
    }
  }, [id]);

  useEffect(() => {
    if (!user || !id) return;
    load().catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, [user, id, load]);

  async function act(path: string, body?: object) {
    setBusy(true);
    try {
      await apiFetch(`/api/v1/strategies/${id}/paper/${path}`, {
        method: "POST",
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  if (!user) return <div className="py-32 text-center text-neutral-500">Loading…</div>;

  const c = (strategy?.config ?? {}) as Record<string, unknown>;

  return (
    <>
      <Nav />
      <main className="w-full max-w-[1400px] mx-auto px-4 py-6 space-y-6">
        <Link href="/strategies" className="text-sm text-neutral-400 hover:text-neutral-200">← All strategies</Link>
        {error && <p className="text-sm text-red-400">{error}</p>}

        {strategy && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-xl font-semibold flex items-center gap-2">
                  {strategy.name}
                  <InfoButton title="Paper trading" text="The engine steps this strategy forward on each new closed candle: it buys on the rule's entry signal and sells on the exit signal (or stop-loss/take-profit), with virtual money. Equity is cash plus the value of any open position. Runs automatically in the background; 'Step now' forces one immediate step." />
                </h1>
                <p className="text-sm text-neutral-500">
                  {c.symbol as string} · {RULE_LABELS[c.rule as string] ?? (c.rule as string)} · {c.timeframe as string}
                  {(c.sl_pct as number) ? ` · SL ${c.sl_pct as number}%` : ""}{(c.tp_pct as number) ? ` · TP ${c.tp_pct as number}%` : ""}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {paper?.active ? (
                  <>
                    <button onClick={() => act("step")} disabled={busy} className="text-sm rounded-md border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800 disabled:opacity-50">Step now</button>
                    <button onClick={() => act("stop")} disabled={busy} className="text-sm rounded-md border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800 disabled:opacity-50">Stop paper</button>
                  </>
                ) : (
                  <button onClick={() => act("start", { initial_capital: 10000 })} disabled={busy} className="text-sm rounded-md bg-emerald-500 text-neutral-950 font-medium px-4 py-1.5 hover:bg-emerald-400 disabled:opacity-50">
                    {strategy.paper ? "Restart paper" : "Start paper ($10k)"}
                  </button>
                )}
                <Link href={`/dashboard`} className="text-sm rounded-md border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800">Backtest</Link>
              </div>
            </div>

            {!paper && <p className="text-sm text-neutral-500">Not paper trading yet. Click “Start paper” to run it forward on live data with $10,000 virtual.</p>}

            {paper && (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <Metric label="Equity" value={money(paper.equity)} />
                  <Metric label="Return" value={pct(paper.return_pct)} cls={signClass(paper.return_pct)} />
                  <Metric label="Cash" value={money(paper.cash)} />
                  <Metric label="Status" value={paper.active ? "Live (paper)" : "Stopped"} cls={paper.active ? "text-emerald-400" : "text-neutral-400"} />
                </div>

                <section className="rounded-xl border border-neutral-800 bg-neutral-900/40 p-4">
                  <h2 className="text-sm font-medium text-neutral-300 mb-2">Open position</h2>
                  {paper.position ? (
                    <div className="flex flex-wrap gap-x-8 gap-y-1 text-sm">
                      <span className="text-neutral-400">{paper.position.symbol}</span>
                      <span>qty <span className="tabular-nums">{paper.position.qty.toFixed(6)}</span></span>
                      <span>entry <span className="tabular-nums">{money(paper.position.entry_price)}</span></span>
                      <span>now <span className="tabular-nums">{money(paper.position.current_price)}</span></span>
                      <span className={signClass(paper.position.unrealized_pnl)}>unrealized {money(paper.position.unrealized_pnl)}</span>
                    </div>
                  ) : (
                    <p className="text-sm text-neutral-500">Flat — no open position (in cash).</p>
                  )}
                </section>

                <section>
                  <h2 className="text-sm font-medium text-neutral-300 mb-3">Trades ({paper.trades.length})</h2>
                  {paper.trades.length === 0 ? (
                    <p className="text-sm text-neutral-500">No trades yet. The engine acts when the strategy signals on a new candle.</p>
                  ) : (
                    <div className="overflow-x-auto rounded-xl border border-neutral-800">
                      <table className="w-full text-sm">
                        <thead className="text-neutral-400 border-b border-neutral-800 text-left">
                          <tr><Th>Side</Th><Th>Entry</Th><Th>Entry px</Th><Th>Exit</Th><Th>Exit px</Th><Th>Qty</Th><Th>P&amp;L</Th><Th>Reason</Th></tr>
                        </thead>
                        <tbody>
                          {paper.trades.map((t, i) => (
                            <tr key={i} className="border-b border-neutral-900">
                              <Td className="uppercase text-neutral-400">{t.side}</Td>
                              <Td className="text-neutral-400">{date(t.entry_time)}</Td>
                              <Td>{money(t.entry_price)}</Td>
                              <Td className="text-neutral-400">{t.exit_time ? date(t.exit_time) : "—"}</Td>
                              <Td>{t.exit_price !== null ? money(t.exit_price) : "open"}</Td>
                              <Td className="tabular-nums">{t.qty.toFixed(6)}</Td>
                              <Td className={signClass(t.pnl)}>{t.pnl !== null ? money(t.pnl) : "—"}</Td>
                              <Td className="text-neutral-500">{t.exit_reason ?? "—"}</Td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              </>
            )}
          </>
        )}
      </main>
    </>
  );
}

function Metric({ label, value, cls = "" }: { label: string; value: string; cls?: string }) {
  return (
    <div className="rounded-lg border border-neutral-800 bg-neutral-900/40 px-4 py-3">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className={`text-lg font-semibold ${cls}`}>{value}</div>
    </div>
  );
}
const Th = ({ children }: { children: React.ReactNode }) => <th className="px-4 py-2 font-medium">{children}</th>;
const Td = ({ children, className = "" }: { children: React.ReactNode; className?: string }) => <td className={`px-4 py-2 ${className}`}>{children}</td>;
