"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useUser } from "@/lib/useUser";

export default function Home() {
  const user = useUser();
  const router = useRouter();

  useEffect(() => {
    if (user === undefined) return; // still loading
    router.replace(user ? "/dashboard" : "/login");
  }, [user, router]);

  return (
    <div className="flex items-center justify-center py-32 text-neutral-500">
      Loading…
    </div>
  );
}
