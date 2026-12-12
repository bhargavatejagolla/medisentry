"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { AuthChangeEvent, Session, User } from "@supabase/supabase-js";
import { createClient } from "@/lib/supabase/client";

type AuthContextValue = {
  user: User | null;
  session: Session | null;
  loading: boolean;
  signOut: () => Promise<void>;
};
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    let supabase: ReturnType<typeof createClient>;
    try { supabase = createClient(); }
    catch { setLoading(false); return; }

    const syncProfile = async (accessToken: string) => {
      const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      try {
        await fetch(`${apiBase}/auth/me`, {
          headers: { Authorization: `Bearer ${accessToken}` },
          cache: "no-store",
        });
      } catch {
        // Authentication remains valid if the API is temporarily unavailable.
        // The next authenticated application request can retry profile provisioning.
      }
    };

    supabase.auth.getSession().then(({ data }: { data: { session: Session | null } }) => {
      if (active) {
        setSession(data.session);
        setLoading(false);
        if (data.session?.access_token) void syncProfile(data.session.access_token);
      }
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange(
      (_event: AuthChangeEvent, nextSession: Session | null) => {
      if (active) {
        setSession(nextSession);
        setLoading(false);
        if (nextSession?.access_token) void syncProfile(nextSession.access_token);
      }
    });
    return () => { active = false; subscription.unsubscribe(); };
  }, []);

  const value = useMemo<AuthContextValue>(() => ({
    user: session?.user ?? null,
    session,
    loading,
    signOut: async () => {
      const supabase = createClient();
      const { error } = await supabase.auth.signOut({ scope: "local" });
      if (error) throw error;
    },
  }), [session, loading]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
