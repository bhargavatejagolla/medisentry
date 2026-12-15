"use client";

import { LogOut, Settings, ShieldAlert, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { recordAuthEvent } from "@/lib/audit";
import {
  Badge,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui";

export function ProfileMenu() {
  const router = useRouter();
  const { user, session, signOut, organizations, activeOrganizationId, activeOrganization, activeRoles, setActiveOrganizationId } = useAuth();
  async function handleSignOut() {
    try {
      if (session) await recordAuthEvent(session, "logout", activeOrganizationId);
      await signOut();
      router.replace("/login");
      router.refresh();
    } catch {
      // Keep the session visible if Supabase could not complete sign-out.
    }
  }
  const label = user?.user_metadata?.display_name || user?.email?.split("@")[0] || "Clinician";
  const initial = String(label).trim().charAt(0).toUpperCase() || "C";
  return (
    <div className="flex items-center gap-2">
      {organizations.length > 0 && (
        <label className="hidden items-center gap-2 text-xs text-[var(--foreground-muted)] sm:flex">
          <span>Workspace</span>
          <select
            aria-label="Active organization"
            value={activeOrganizationId ?? ""}
            onChange={(event) => setActiveOrganizationId(event.target.value)}
            className="max-w-44 rounded-md border border-[var(--color-border)] bg-[var(--surface)] px-2 py-1.5 text-xs text-[var(--foreground)]"
          >
            {organizations.map((organization) => (
              <option key={organization.id} value={organization.id}>{organization.name}</option>
            ))}
          </select>
        </label>
      )}
      <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="secondary"
          size="sm"
          aria-label="Open user profile menu"
          className="h-8 gap-2 px-2.5"
        >
          <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--brand-700)] text-[11px] font-semibold text-white">
            {initial}
          </span>
          <span className="hidden text-xs font-medium sm:inline">
            {label}
          </span>
        </Button>
      </DropdownMenuTrigger>

      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="flex items-center justify-between normal-case tracking-normal">
          <div>
            <div className="text-xs font-semibold text-[var(--foreground)]">
              {user?.email ?? "Authenticated workspace"}
            </div>
            <div className="text-[11px] font-normal text-[var(--foreground-subtle)]">
              {activeOrganization ? activeOrganization.name : "No active organization"}
            </div>
          </div>
          <Badge variant={activeRoles.length > 0 ? "neutral" : "warning"}>
            {activeRoles[0] ?? "Pending org"}
          </Badge>
        </DropdownMenuLabel>

        <DropdownMenuSeparator />

        <DropdownMenuItem disabled className="justify-between">
          <span className="flex items-center gap-2">
            <User className="h-3.5 w-3.5" />
            Profile details
          </span>
          <span className="text-[10px] text-[var(--foreground-subtle)]">
            Active
          </span>
        </DropdownMenuItem>

        <DropdownMenuItem disabled className="justify-between">
          <span className="flex items-center gap-2">
            <Settings className="h-3.5 w-3.5" />
            Account settings
          </span>
          <span className="text-[10px] text-[var(--foreground-subtle)]">
            Managed
          </span>
        </DropdownMenuItem>

        <DropdownMenuSeparator />

        <DropdownMenuItem onSelect={(event) => { event.preventDefault(); void handleSignOut(); }}>
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </DropdownMenuItem>

        <div className="mt-1 flex items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--surface-sunken)] px-2.5 py-1.5 text-[10px] text-[var(--foreground-subtle)]">
          <ShieldAlert className="h-3 w-3 shrink-0" />
          Protected by organization RBAC, patient-level access, and PostgreSQL RLS.
        </div>
      </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
