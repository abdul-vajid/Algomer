"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { supabase } from "@/lib/supabase";
import { useUser } from "@/lib/useUser";
import { InfoButton } from "@/components/InfoButton";

export function Nav() {
  const user = useUser();
  const router = useRouter();
  const pathname = usePathname();

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/login");
  }

  const navCls = (active: boolean) =>
    `text-sm transition ${
      active ? "text-emerald-400" : "text-neutral-400 hover:text-neutral-200"
    }`;
  const onBacktests =
    pathname?.startsWith("/dashboard") || pathname?.startsWith("/backtests") || false;
  const onSignals = pathname?.startsWith("/signals") || false;
  const onMarkets = pathname?.startsWith("/markets") || false;

  return (
    <header className="border-b border-neutral-800 bg-neutral-950/80 backdrop-blur sticky top-0 z-10">
      <div className="mx-auto max-w-5xl px-4 h-14 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <Link href="/dashboard" className="font-semibold tracking-tight">
            Algomer<span className="text-emerald-400">.</span>
          </Link>
          {user && (
            <nav className="flex items-center gap-4">
              <Link href="/markets" className={navCls(onMarkets)}>Markets</Link>
              <Link href="/dashboard" className={navCls(onBacktests)}>Backtests</Link>
              <Link href="/signals" className={navCls(onSignals)}>Signals</Link>
            </nav>
          )}
        </div>
        {user && (
          <div className="flex items-center gap-4 text-sm text-neutral-400">
            <InfoButton
              align="right"
              title="How Algomer works"
              text="Markets: live prices + charts (real Binance data, polled). Signals: rule-based BUY/SELL/HOLD readings with confidence. Backtests: replay a strategy over 3 years of history to see how it would have performed, with an equity curve and trade ledger. No real-money trading — everything here is research and simulation."
            />
            <span className="hidden sm:inline">{user.email}</span>
            <button
              onClick={signOut}
              className="rounded-md border border-neutral-700 px-3 py-1 hover:bg-neutral-800 transition"
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
