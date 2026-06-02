"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { supabase } from "@/lib/supabase";
import { useUser } from "@/lib/useUser";
import { apiFetch } from "@/lib/api";
import { AlertEvent } from "@/lib/types";
import { InfoButton } from "@/components/InfoButton";

const TABS = [
  { href: "/markets", label: "Markets" },
  { href: "/scanner", label: "Scanner" },
  { href: "/signals", label: "Signals" },
  { href: "/plan", label: "Trade Plan" },
  { href: "/strategies", label: "Strategies" },
  { href: "/backtests", label: "Backtests", match: ["/dashboard", "/backtests"] },
  { href: "/alerts", label: "Alerts" },
];

export function Nav() {
  const user = useUser();
  const router = useRouter();
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    if (!user) return;
    const load = () =>
      apiFetch<AlertEvent[]>("/api/v1/notifications?unread_only=true&limit=100")
        .then((e) => setUnread(e.length))
        .catch(() => {});
    load();
    const id = setInterval(load, 20_000);
    return () => clearInterval(id);
  }, [user, pathname]);

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/login");
  }

  const isActive = (t: (typeof TABS)[number]) =>
    (t.match ?? [t.href]).some((p) => pathname?.startsWith(p));

  return (
    <header className="border-b border-neutral-800 bg-neutral-950/80 backdrop-blur sticky top-0 z-10">
      <div className="mx-auto max-w-[2000px] px-4 h-14 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <Link href="/markets" className="font-semibold tracking-tight">
            Algomer<span className="text-emerald-400">.</span>
          </Link>
          {user && (
            <nav className="flex items-center gap-4">
              {TABS.map((t) => (
                <Link
                  key={t.href}
                  href={t.href === "/backtests" ? "/dashboard" : t.href}
                  className={`text-sm transition ${
                    isActive(t) ? "text-emerald-400" : "text-neutral-400 hover:text-neutral-200"
                  }`}
                >
                  {t.label}
                </Link>
              ))}
            </nav>
          )}
        </div>
        {user && (
          <div className="flex items-center gap-4 text-sm text-neutral-400">
            <Link href="/alerts" className="relative" aria-label="Notifications">
              <span className="text-lg leading-none">🔔</span>
              {unread > 0 && (
                <span className="absolute -top-1.5 -right-1.5 min-w-4 h-4 px-1 grid place-items-center rounded-full bg-emerald-500 text-neutral-950 text-[10px] font-bold">
                  {unread > 9 ? "9+" : unread}
                </span>
              )}
            </Link>
            <InfoButton
              align="right"
              title="How Algomer works"
              text="Markets: live charts. Scanner: every coin's signals at a glance. Signals: per-rule readings. Backtests: replay strategies on history. Alerts: a server-side watcher pings you when your conditions trigger. No real-money trading — research and simulation only."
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
