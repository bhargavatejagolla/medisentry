import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-[var(--radius-pill)] px-2.5 py-0.5 text-[11px] font-semibold tracking-wide transition-colors",
  {
    variants: {
      variant: {
        neutral:
          "border border-[var(--border)] bg-[var(--surface-raised)] text-[var(--foreground-muted)]",
        brand:
          "border border-[var(--glass-border)] bg-[var(--brand-800)]/60 text-[var(--brand-300)]",
        success:
          "border border-[var(--status-active-border)] bg-[var(--status-active-bg)] text-[var(--status-active-fg)]",
        warning:
          "border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] text-[var(--severity-moderate-fg)]",
        danger:
          "border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] text-[var(--severity-high-fg)]",
        info:
          "border border-[var(--severity-review-border)] bg-[var(--severity-review-bg)] text-[var(--severity-review-fg)]",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
