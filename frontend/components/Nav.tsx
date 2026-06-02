"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { supabase } from "@/lib/supabase";
import { useUser } from "@/lib/useUser";

export function Nav() {
  const user = useUser();
  const router = useRouter();

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/login");
  }

  return (
    <header className="border-b border-neutral-800 bg-neutral-950/80 backdrop-blur sticky top-0 z-10">
      <div className="mx-auto max-w-5xl px-4 h-14 flex items-center justify-between">
        <Link href="/dashboard" className="font-semibold tracking-tight">
          Algomer<span className="text-emerald-400">.</span>
        </Link>
        {user && (
          <div className="flex items-center gap-4 text-sm text-neutral-400">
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
