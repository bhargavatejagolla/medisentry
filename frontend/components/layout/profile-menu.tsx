"use client";

import { LogOut, Settings, ShieldAlert, User } from "lucide-react";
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
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="secondary"
          size="sm"
          aria-label="Open user profile menu"
          className="h-8 gap-2 px-2.5"
        >
          <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--brand-700)] text-[11px] font-semibold text-white">
            C
          </span>
          <span className="hidden text-xs font-medium sm:inline">
            Clinician
          </span>
        </Button>
      </DropdownMenuTrigger>

      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="flex items-center justify-between normal-case tracking-normal">
          <div>
            <div className="text-xs font-semibold text-[var(--foreground)]">
              Prototype Workspace
            </div>
            <div className="text-[11px] font-normal text-[var(--foreground-subtle)]">
              Auth connects in Phase 2
            </div>
          </div>
          <Badge variant="neutral">Staging</Badge>
        </DropdownMenuLabel>

        <DropdownMenuSeparator />

        <DropdownMenuItem disabled className="justify-between">
          <span className="flex items-center gap-2">
            <User className="h-3.5 w-3.5" />
            Profile details
          </span>
          <span className="text-[10px] text-[var(--foreground-subtle)]">
            Phase 2
          </span>
        </DropdownMenuItem>

        <DropdownMenuItem disabled className="justify-between">
          <span className="flex items-center gap-2">
            <Settings className="h-3.5 w-3.5" />
            Account settings
          </span>
          <span className="text-[10px] text-[var(--foreground-subtle)]">
            Phase 2
          </span>
        </DropdownMenuItem>

        <DropdownMenuSeparator />

        <DropdownMenuItem disabled className="justify-between">
          <span className="flex items-center gap-2">
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </span>
          <span className="text-[10px] text-[var(--foreground-subtle)]">
            Auth pending
          </span>
        </DropdownMenuItem>

        <div className="mt-1 flex items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--surface-sunken)] px-2.5 py-1.5 text-[10px] text-[var(--foreground-subtle)]">
          <ShieldAlert className="h-3 w-3 shrink-0" />
          Supabase Auth + RLS connects in Phase 2.
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
