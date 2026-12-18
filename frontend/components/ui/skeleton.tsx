import * as React from "react";
import { ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";

export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "skeleton-shimmer rounded-[var(--radius-sm)] border border-[var(--border)]/50",
        className
      )}
      {...props}
    />
  );
}

export function ClinicalLoader({
  label = "Loading clinical workspace…",
  sublabel = "Synchronizing verified records and safety context",
  compact = false,
  className,
}: {
  label?: string;
  sublabel?: string;
  compact?: boolean;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center gap-3.5 rounded-[var(--radius-lg)] border border-[var(--glass-border)] bg-[var(--surface)] shadow-[var(--shadow-sm)]",
        compact ? "px-3.5 py-2.5" : "px-4 py-3.5",
        className
      )}
    >
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center">
        <span
          className="absolute inset-0 animate-spin rounded-full border-2 border-[var(--primary)]/20 border-t-[var(--primary)]"
          aria-hidden="true"
        />
        <span
          className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--nav-active-bg)] text-[var(--primary)]"
          aria-hidden="true"
        >
          <ShieldCheck className="h-3.5 w-3.5" />
        </span>
      </div>
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-[var(--foreground)]">{label}</p>
        {!compact && sublabel && (
          <p className="truncate text-xs text-[var(--foreground-muted)]">{sublabel}</p>
        )}
      </div>
    </div>
  );
}
