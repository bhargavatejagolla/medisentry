"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { AuthChangeEvent, Session, User } from "@supabase/supabase-js";
import { createClient } from "@/lib/supabase/client";
import { storeActiveOrganizationId } from "@/lib/active-organization";

export type OrganizationMembership = {
  id: string;
  name: string;
  slug: string;
  roles: string[];
  permissions?: string[];
};

type AuthContextValue = {
  user: User | null;
  session: Session | null;
  loading: boolean;
  organizations: OrganizationMembership[];
  activeOrganizationId: string | null;
  activeOrganization: OrganizationMembership | null;
  activeRoles: string[];
  activePermissions: string[];
  hasPermission: (permission: string) => boolean;
  setActiveOrganizationId: (organizationId: string) => void;
  signOut: () => Promise<void>;
};
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [organizations, setOrganizations] = useState<OrganizationMembership[]>([]);
  const [activeOrganizationId, setActiveOrganizationIdState] = useState<string | null>(null);

  const setActiveOrganizationId = useCallback((organizationId: string) => {
    if (!organizations.some((organization) => organization.id === organizationId)) return;
    storeActiveOrganizationId(organizationId);
    setActiveOrganizationIdState(organizationId);
  }, [organizations]);

  useEffect(() => {
    let active = true;
    let supabase: ReturnType<typeof createClient>;
    try { supabase = createClient(); }
    catch {
      void Promise.resolve().then(() => setLoading(false));
      return;
    }

    let syncedToken: string | null = null;
    const syncIdentity = async (accessToken: string) => {
      const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      try {
        const [, response] = await Promise.all([
          fetch(`${apiBase}/auth/me`, {
            headers: { Authorization: `Bearer ${accessToken}` },
            cache: "no-store",
          }),
          fetch(`${apiBase}/auth/organizations`, {
            headers: { Authorization: `Bearer ${accessToken}` },
            cache: "no-store",
          }),
        ]);
        if (!response.ok) return;
        const memberships = await response.json() as OrganizationMembership[];
        if (!active) return;
        syncedToken = accessToken;
        setOrganizations(memberships);
        const storedId = window.localStorage.getItem("medisentry.activeOrganizationId");
        const selected = memberships.find((item) => item.id === storedId) ?? memberships[0] ?? null;
        if (selected) {
          storeActiveOrganizationId(selected.id);
          setActiveOrganizationIdState(selected.id);
        } else {
          window.localStorage.removeItem("medisentry.activeOrganizationId");
          setActiveOrganizationIdState(null);
        }
      } catch {
        // The next authenticated request can retry if the API is temporarily unavailable.
      }
    };

    supabase.auth.getSession().then(async ({ data }: { data: { session: Session | null } }) => {
      if (!active) return;
      setSession(data.session);
      if (data.session?.access_token) {
        await syncIdentity(data.session.access_token);
      }
      if (active) setLoading(false);
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange(
      (_event: AuthChangeEvent, nextSession: Session | null) => {
      if (!active) return;
      setSession(nextSession);
      if (nextSession?.access_token) {
        if (nextSession.access_token === syncedToken) {
          setLoading(false);
          return;
        }
        setLoading(true);
        void syncIdentity(nextSession.access_token).finally(() => {
          if (active) setLoading(false);
        });
      } else {
        syncedToken = null;
        setOrganizations([]);
        setActiveOrganizationIdState(null);
        window.localStorage.removeItem("medisentry.activeOrganizationId");
        setLoading(false);
      }
    });
    return () => { active = false; subscription.unsubscribe(); };
  }, []);

  const value = useMemo<AuthContextValue>(() => {
    const activeOrg = organizations.find((o) => o.id === activeOrganizationId) ?? null;
    const roles = activeOrg?.roles ?? [];
    const permissions = activeOrg?.permissions ?? [];
    return {
      user: session?.user ?? null,
      session,
      loading,
      organizations,
      activeOrganizationId,
      activeOrganization: activeOrg,
      activeRoles: roles,
      activePermissions: permissions,
      hasPermission: (permission: string) => permissions.includes(permission),
      setActiveOrganizationId,
      signOut: async () => {
        const supabase = createClient();
        const { error } = await supabase.auth.signOut({ scope: "local" });
        if (error) throw error;
      },
    };
  }, [session, loading, organizations, activeOrganizationId, setActiveOrganizationId]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
