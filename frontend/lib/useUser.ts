"use client";

import { useEffect, useState } from "react";
import { supabase } from "./supabase";

export interface SessionUser {
  id: string;
  email?: string;
}

/** undefined = still loading, null = signed out, object = signed in. */
export function useUser(): SessionUser | null | undefined {
  const [user, setUser] = useState<SessionUser | null | undefined>(undefined);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      const s = data.session;
      setUser(s ? { id: s.user.id, email: s.user.email ?? undefined } : null);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(
        session
          ? { id: session.user.id, email: session.user.email ?? undefined }
          : null,
      );
    });
    return () => sub.subscription.unsubscribe();
  }, []);

  return user;
}
