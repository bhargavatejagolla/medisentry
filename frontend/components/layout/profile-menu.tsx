"use client";

import { useState } from "react";
import { AlertTriangle, LogOut, Settings, ShieldAlert, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { recordAuthEvent } from "@/lib/audit";
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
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
  const [confirmSignOutOpen, setConfirmSignOutOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  async function handleSignOut() {
    setSigningOut(true);
    try {
      if (session) await recordAuthEvent(session, "logout", activeOrganizationId);
      await signOut();
      setConfirmSignOutOpen(false);
      router.replace("/login");
      router.refresh();
    } catch {
      // Keep the session visible if Supabase could not complete sign-out.
    } finally {
      setSigningOut(false);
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
            className="max-w-44 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 text-xs text-[var(--foreground)]"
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
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--primary)] text-[11px] font-semibold text-[var(--primary-foreground)]">
              {initial}
            </span>
            <span className="hidden text-xs font-medium sm:inline">
              {label}
            </span>
          </Button>
        </DropdownMenuTrigger>

        <DropdownMenuContent align="end" className="w-72">
          <DropdownMenuLabel className="flex items-start justify-between gap-2 normal-case tracking-normal">
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-[var(--foreground)]">
                {user?.email ?? "Authenticated workspace"}
              </div>
              <div className="truncate text-[11px] font-normal text-[var(--foreground-subtle)]">
                {activeOrganization ? activeOrganization.name : "No active organization"}
              </div>
            </div>
            <Badge variant={activeRoles.length > 0 ? "neutral" : "warning"} className="shrink-0">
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

          <DropdownMenuItem
            onSelect={(event) => {
              event.preventDefault();
              setConfirmSignOutOpen(true);
            }}
            className="text-[var(--severity-high-fg)] focus:bg-[var(--severity-high-bg)] focus:text-[var(--severity-high-fg)]"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out…
          </DropdownMenuItem>

          <div className="mt-1 flex items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-sunken)] px-2.5 py-1.5 text-[10px] text-[var(--foreground-subtle)]">
            <ShieldAlert className="h-3 w-3 shrink-0 text-[var(--primary)]" />
            Protected by organization RBAC, patient-level access, and PostgreSQL RLS.
          </div>
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={confirmSignOutOpen} onOpenChange={setConfirmSignOutOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <div className="mb-2 flex items-center gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] text-[var(--severity-moderate-dot)]">
                <AlertTriangle className="h-4 w-4" />
              </div>
              <div>
                <DialogTitle>Confirm Sign Out</DialogTitle>
                <p className="text-xs text-[var(--foreground-muted)]">
                  {activeOrganization ? activeOrganization.name : "MediSentry Workspace"}
                </p>
              </div>
            </div>
            <DialogDescription className="text-sm leading-relaxed text-[var(--foreground-muted)]">
              <strong className="text-[var(--foreground)]">Clinical Caution:</strong> Any unsaved clinical notes, prescription edits, or pending review drafts in this tab will not be saved. You will be signed out of{" "}
              <span className="font-medium text-[var(--foreground)]">{user?.email ?? "your account"}</span>.
            </DialogDescription>
          </DialogHeader>

          <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] px-3 py-2 text-xs text-[var(--foreground-muted)]">
            Your logout event will be recorded in the organization audit log for clinical security compliance.
          </div>

          <DialogFooter className="gap-2 sm:gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setConfirmSignOutOpen(false)}
              disabled={signingOut}
            >
              Stay signed in
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={() => void handleSignOut()}
              disabled={signingOut}
            >
              <LogOut className="h-3.5 w-3.5" />
              {signingOut ? "Signing out…" : "Sign out securely"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
